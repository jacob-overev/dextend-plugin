/* Dextend | Developed by Overev. Read-only BR/EDR events on the built-in hci0. */
enum { HCI_DISCONNECT = 5, HCI_HARDWARE_ERROR = 16, HCI_IO_RESPONSE = 50,
       HCI_COMPARE = 51, HCI_PAIR_COMPLETE = 54 };
static struct {
    uint8_t peer[6];
    int can_compare;
    uint64_t expires;
    char digits[7];
} pairing_display;

static void pairing_clear(void)
{
    memset(&pairing_display, 0, sizeof pairing_display);
}

static void pairing_event(const uint8_t *p, size_t n, uint64_t now)
{
    if (n < 3 || p[0] != 4 || n != 3u + p[2])
        return;
    if (p[1] == HCI_IO_RESPONSE && p[2] == 9) {
        pairing_clear();
        /* The phone has a display and can confirm. Ignore OOB pairing. */
        pairing_display.can_compare = (p[9] == 1 || p[9] == 4) && !p[10];
        memcpy(pairing_display.peer, p + 3, 6);
        pairing_display.expires = now + 60000;
    } else if (p[1] == HCI_COMPARE && p[2] == 10) {
        if (!pairing_display.can_compare || now >= pairing_display.expires ||
            memcmp(pairing_display.peer, p + 3, 6)) {
            pairing_clear();
            return;
        }
        uint32_t number = p[9] | (uint32_t)p[10] << 8 | (uint32_t)p[11] << 16 | (uint32_t)p[12] << 24;
        if (number > 999999) {
            pairing_clear();
            return;
        }
        snprintf(pairing_display.digits, sizeof pairing_display.digits, "%06u", (unsigned)number);
        pairing_display.expires = now + 60000;
    } else if ((p[1] == HCI_PAIR_COMPLETE && p[2] == 7 && !memcmp(pairing_display.peer, p + 4, 6)) ||
               p[1] == HCI_DISCONNECT || p[1] == HCI_HARDWARE_ERROR)
        pairing_clear();
}

/* Linux HCI raw socket ABI, available on the OEM kernel without libbluetooth.
   Subscribe only to the five event types above. No commands, keys or ACL data. */
static void pairing_poll(uint64_t now)
{
    static int fd = -1;
    static uint64_t retry;
    if (pairing_display.expires && now >= pairing_display.expires)
        pairing_clear();
    if (fd < 0) {
        if (now < retry) return;
        retry = now + 5000;
        struct { unsigned short family, device, channel; } addr = {AF_BLUETOOTH, 0, 0};
        struct { uint32_t type, events[2]; uint16_t opcode; } filter = {
            1u << 4, {(1u << HCI_DISCONNECT) | (1u << HCI_HARDWARE_ERROR),
            (1u << (HCI_IO_RESPONSE-32)) | (1u << (HCI_COMPARE-32)) | (1u << (HCI_PAIR_COMPLETE-32))}, 0};
        fd = socket(AF_BLUETOOTH, SOCK_RAW | SOCK_NONBLOCK | SOCK_CLOEXEC, 1);
        if (fd < 0) return;
        if (setsockopt(fd, 0, 2, &filter, sizeof filter) ||
            bind(fd, (struct sockaddr *)&addr, sizeof addr))
            goto lost;
    }
    for (int i = 0; i < 16; i++) {
        uint8_t event[32];
        ssize_t n = recv(fd, event, sizeof event, 0);
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR)) return;
        if (n <= 0) goto lost;
        pairing_event(event, (size_t)n, now);
    }
    return;
lost:
    close(fd);
    fd = -1;
    retry = now + 5000;
    pairing_clear();
}
