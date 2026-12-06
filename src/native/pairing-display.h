/* Dextend | Developed by Overev. Passive observation of BR/EDR pairing on hci0. */
enum {
    HCI_CONNECT_COMPLETE = 3, HCI_CONNECT_REQUEST = 4, HCI_DISCONNECT = 5,
    HCI_AUTH_COMPLETE = 6, HCI_HARDWARE_ERROR = 16, HCI_LINK_KEY_REQUEST = 23, HCI_IO_REQUEST = 49, HCI_IO_RESPONSE = 50,
    HCI_COMPARE = 51, HCI_PAIR_COMPLETE = 54
};
struct pairing_attempt {
    uint8_t peer[6];
    int request, local, remote, mitm;
    uint64_t expires;
    uint64_t show_after;
    uint32_t candidate;
    char digits[7];
};
static struct pairing_attempt pairing_display;
static unsigned pairing_revision;
static int pairing_fd = -1;
static struct {
    uint8_t peer[6];
    uint16_t handle;
    int known, outgoing, reported;
} pairing_acl;
static uint8_t dialing_peer[6];
static int dialing;

static void pairing_clear(void)
{
    if (*pairing_display.digits)
        ++pairing_revision;
    memset(&pairing_display, 0, sizeof pairing_display);
}

/* Short failed handshakes can repeat continuously after a phone disconnects.
   Publish only a still-live request after draining queued controller events. */
static void pairing_publish(uint64_t now)
{
    struct pairing_attempt *a = &pairing_display;
    if (a->show_after && now >= a->show_after && now < a->expires) {
        snprintf(a->digits, sizeof a->digits, "%06u", (unsigned)a->candidate);
        a->show_after = 0;
        ++pairing_revision;
    }
}

static int comparison_capable(const uint8_t *cap)
{
    /* DisplayYesNo or KeyboardDisplay, in-band, valid BR/EDR authentication requirements. */
    return (cap[0] == 1 || cap[0] == 4) && cap[1] == 0 && cap[2] <= 5;
}

static void pairing_event(const uint8_t *p, size_t n, uint64_t now)
{
    struct pairing_attempt *a = &pairing_display;
    if (a->expires && now >= a->expires)
        pairing_clear();
    /* Outgoing ACL setup or authentication can precede every incoming pairing event. */
    if (n >= 4 && p[0] == 1 && p[2] == 4 &&
        ((p[1] == 5 && p[3] == 13 && n == 17) || (p[1] == 0x11 && p[3] == 2 && n == 6))) {
        if (p[1] == 5) {
            memcpy(dialing_peer, p + 4, 6);
            dialing = 1;
        }
        pairing_clear();
        return;
    }
    /* Host -> controller: IO Capability Request Reply, opcode 0x042b. */
    if (n == 13 && p[0] == 1 && p[1] == 0x2b && p[2] == 4 && p[3] == 9) {
        if (a->request && !memcmp(a->peer, p + 4, 6)) {
            a->local = comparison_capable(p + 10);
            a->mitm |= p[12] & 1;
        }
        return;
    }
    if (n < 3 || p[0] != 4 || n != 3u + p[2])
        return;
    /* A new ACL or key lookup may lead to a reconnect with no numeric prompt. */
    if ((p[1] == HCI_CONNECT_REQUEST && p[2] == 10 && p[12] == 1) ||
        (p[1] == HCI_CONNECT_COMPLETE && p[2] == 11 && p[12] == 1) ||
        (p[1] == HCI_LINK_KEY_REQUEST && p[2] == 6)) {
        pairing_clear();
        /* A fresh connection can reuse the same ACL handle before the next
           supervisor tick. Invalidate the old failure before handling it. */
        if (pairing_acl.reported && (p[1] == HCI_CONNECT_REQUEST || p[1] == HCI_CONNECT_COMPLETE)) {
            marker("outgoing-auth-failed", "");
            pairing_acl.reported = 0;
            pairing_acl.outgoing = 0;
        }
        if (p[1] == HCI_CONNECT_REQUEST && !memcmp(dialing_peer, p + 3, 6))
            dialing = 0;
        if (p[1] == HCI_CONNECT_COMPLETE && !p[3]) {
            pairing_acl.outgoing = dialing && !memcmp(dialing_peer, p + 6, 6);
            pairing_acl.reported = 0;
            memcpy(pairing_acl.peer, p + 6, 6);
            pairing_acl.handle = (uint16_t)(p[4] | p[5] << 8);
            pairing_acl.known = 1;
        }
        if (p[1] == HCI_CONNECT_COMPLETE && !memcmp(dialing_peer, p + 6, 6))
            dialing = 0;
        return;
    }
    if (p[1] == HCI_AUTH_COMPLETE && p[2] == 3 &&
        (p[3] == 0x05 || p[3] == 0x17) && pairing_acl.known && pairing_acl.outgoing &&
        !pairing_acl.reported && pairing_acl.handle == (p[4] | p[5] << 8)) {
        const uint8_t *b = pairing_acl.peer;
        char value[48];
        snprintf(value, sizeof value, "%02X:%02X:%02X:%02X:%02X:%02X %u\n",
                 b[5], b[4], b[3], b[2], b[1], b[0], (unsigned)pairing_acl.handle);
        marker("outgoing-auth-failed", value);
        pairing_acl.reported = 1;
    }
    if ((p[1] == HCI_IO_REQUEST && p[2] == 6) || (p[1] == HCI_IO_RESPONSE && p[2] == 9)) {
        /* Either capability event can come first. A repeated half starts a new attempt,
           even for the same address, and invalidates any outstanding comparison. */
        if (!a->expires || memcmp(a->peer, p + 3, 6) || *a->digits || a->show_after ||
            (p[1] == HCI_IO_REQUEST ? a->request : a->remote)) {
            pairing_clear();
            memcpy(a->peer, p + 3, 6);
        }
        a->expires = now + 60000;
        if (p[1] == HCI_IO_REQUEST)
            a->request = 1;
        else {
            a->remote = comparison_capable(p + 9) ? 1 : -1;
            a->mitm |= p[11] & 1;
        }
    } else if (p[1] == HCI_COMPARE && p[2] == 10 && !memcmp(a->peer, p + 3, 6)) {
        uint32_t value = p[9] | (uint32_t)p[10] << 8 | (uint32_t)p[11] << 16 | (uint32_t)p[12] << 24;
        if (!a->local || a->remote != 1 || !a->mitm)
            return;
        if (value > 999999) {
            pairing_clear();
            return;
        }
        if ((a->show_after || *a->digits) && value == a->candidate)
            return;
        if (*a->digits) {
            a->digits[0] = 0;
            ++pairing_revision;
        }
        a->candidate = value;
        a->show_after = now + 1000;
        a->expires = now + 60000;
    } else if (p[1] == HCI_DISCONNECT && p[2] == 4 && !p[3]) {
        int matches = pairing_acl.known && pairing_acl.handle == (p[4] | p[5] << 8);
        if (matches || !pairing_acl.known || memcmp(a->peer, pairing_acl.peer, 6))
            pairing_clear();
        if (matches)
            pairing_acl.known = 0;
    } else if (p[1] == HCI_PAIR_COMPLETE && p[2] == 7 && !memcmp(a->peer, p + 4, 6)) {
        pairing_clear();
    } else if (p[1] == HCI_HARDWARE_ERROR) {
        pairing_clear();
        pairing_acl.known = dialing = 0;
    }
}

static void pairing_poll(uint64_t now)
{
    static uint64_t retry;
    if (pairing_display.expires && now >= pairing_display.expires)
        pairing_clear();
    if (pairing_fd < 0) {
        if (now < retry) return;
        retry = now + 5000;
        struct { unsigned short family, device, channel; } addr = {AF_BLUETOOTH, 0, 0};
        struct { uint32_t type, events[2]; uint16_t opcode; } filter = {
            (1u << 1) | (1u << 4), {(1u << HCI_CONNECT_COMPLETE) | (1u << HCI_CONNECT_REQUEST) | (1u << HCI_DISCONNECT) |
            (1u << HCI_AUTH_COMPLETE) | (1u << HCI_HARDWARE_ERROR) | (1u << HCI_LINK_KEY_REQUEST),
            (1u << (HCI_IO_REQUEST-32)) | (1u << (HCI_IO_RESPONSE-32)) |
            (1u << (HCI_COMPARE-32)) | (1u << (HCI_PAIR_COMPLETE-32))}, 0};
        pairing_fd = socket(AF_BLUETOOTH, SOCK_RAW | SOCK_NONBLOCK | SOCK_CLOEXEC, 1);
        if (pairing_fd < 0) return;
        if (setsockopt(pairing_fd, 0, 2, &filter, sizeof filter) ||
            bind(pairing_fd, (struct sockaddr *)&addr, sizeof addr))
            goto lost;
    }
    for (int i = 0; i < 64; ++i) {
        uint8_t header[3], packet[18];
        ssize_t n = recv(pairing_fd, header, sizeof header, MSG_PEEK);
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
            pairing_publish(now);
            return;
        }
        if (n < 0 && errno == EINTR) return;
        if (n <= 0) goto lost;
        /* Linux's HCI event mask cannot filter outgoing command opcodes. Peek only
           at the type and opcode; discard unrelated datagrams without reading payloads. */
        int relevant = header[0] == 4 ||
                       (n == 3 && header[0] == 1 && header[2] == 4 &&
                        (header[1] == 0x2b || header[1] == 5 || header[1] == 0x11));
        n = recv(pairing_fd, packet, relevant ? sizeof packet : 0, MSG_TRUNC);
        if (n < 0) goto lost;
        if (relevant && (size_t)n <= sizeof packet)
            pairing_event(packet, (size_t)n, now);
    }
    /* Overloaded observer: discard the backlog and resume from a new handshake. */
lost:
    close(pairing_fd);
    pairing_fd = -1;
    pairing_acl.known = dialing = 0;
    retry = now + 5000;
    pairing_clear();
}
