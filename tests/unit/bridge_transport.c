/* Dextend | Developed by Overev. CCU deadlines run against a controlled clock. */
#define clock_gettime fixture_clock_gettime
#define main bridge_program
#include "../../src/native/probe.c"
#undef main
#undef clock_gettime
#include <assert.h>
#include <termios.h>

static uint64_t now_ms = 100000;
int fixture_clock_gettime(clockid_t clock_id, struct timespec *ts)
{
    (void)clock_id;
    ts->tv_sec = (time_t)(now_ms / 1000);
    ts->tv_nsec = (long)(now_ms % 1000) * 1000000;
    return 0;
}

static void expect_marker(const char *name, const char *expected)
{
    size_t n = 0;
    unsigned char *value = load_file(name, &n);
    assert(value && n == strlen(expected) && !memcmp(value, expected, n));
    free(value);
}

static void test_ccu_configuration_and_deadlines(void)
{
    device_path = "/dev/null";
    assert(!setenv("YAMAHA_CCU_STATE", "usb-state", 1));
    const char *pending[] = {"", "DISCONNECTED\n", "CONNECTED\n"};
    for (size_t i = 0; i < sizeof(pending) / sizeof(pending[0]); i++) {
        marker("usb-state", pending[i]);
        retry_at = 0;
        connection_tick();
        assert(link_fd == -1 && !tx_head && retry_at == now_ms + 1000);
    }
    marker("usb-state", "CONFIGURED\n");
    now_ms = retry_at - 1;
    connection_tick();
    assert(link_fd == -1 && !tx_head);
    now_ms++;
    connection_tick();
    assert(link_fd >= 0 && tx_head && tx_head->size == 8);
    assert(!memcmp(tx_head->data, "\x10\x07\x01\0\0\0\0\0", 8));
    assert(session_deadline == now_ms + 8000);
    expect_marker("ccu-fd", "open\n");
    now_ms = session_deadline - 1;
    connection_tick();
    assert(link_fd >= 0 && !marked("ccu-recover"));
    now_ms++;
    connection_tick();
    assert(link_fd == -1 && !tx_head);
    expect_marker("ccu-fd", "closed\n");
    expect_marker("ccu-recover", "response_timeout");
    now_ms += 60000;
    connection_tick();
    assert(link_fd == -1);
    unmark("ccu-recover");
    marker("ccu-preparing", "1");
    connection_tick();
    assert(link_fd == -1);
    unmark("ccu-preparing");
    connection_tick();
    assert(link_fd >= 0 && modern_start && tx_head);
    assert(tx_head->data[0] == 0x10);
    struct sdl_tags offer = {0};
    assert(sdl_read_tags(tx_head->data + 8, tx_head->size - 8, &offer));
    assert(offer.version && !strcmp(offer.version, "5.3.0"));
    marker("ccu-preparing", "1");
    connection_tick();
    assert(link_fd == -1 && !marked("ccu-recover"));
}

static void test_video_guard_after_focus_resume(void)
{
    link_fd = open("/dev/null", O_RDWR);
    assert(link_fd >= 0);
    registered = video_guard = video_ack = video_requested = 1;
    session = 1;
    version = 4;
    video_guard_sent = video_guard_written = 4;
    last_video_ack_progress = last_ccu_rx = now_ms;
    now_ms += 9000;
    connection_tick();
    assert(!video_ending && !guard_restarts);
    const char json[] = "{\"hmiLevel\":\"LIMITED\",\"videoStreamingState\":\"STREAMABLE\"}";
    unsigned char rpc[sizeof(json) + 12] = {0};
    put32(rpc, (2U << 28) | 32768);
    put32(rpc + 8, sizeof(json) - 1);
    memcpy(rpc + 12, json, sizeof(json) - 1);
    log_rpc(rpc, sizeof(json) + 11);
    assert(video_allowed && !hmi_full && video_ack);
    now_ms += 7999;
    last_ccu_rx = now_ms;
    connection_tick();
    assert(video_ack && !video_ending && !guard_restarts);
    now_ms++;
    connection_tick();
    assert(!video_ack && video_ending && guard_restarts == 1 && registered);
    assert(tx_tail && tx_tail->data[1] == 11 && tx_tail->data[2] == 4);
    clear_tx();
    close(link_fd);
}

static void test_phone_phase_and_heartbeat(void)
{
    const unsigned char ready[] = {3,0,0,0}, reset[] = {1,0,0,0}, gone[] = {102,0,0,0};
    source_guard_blocked = 1;
    assert(!live_packet(5, ready, 4) && !carplay_ready);
    assert(!live_packet(5, reset, 4) && !source_guard_blocked);
    assert(!live_packet(5, ready, 4) && carplay_ready);
    assert(phone_ready_since == now_ms);
    health_tick();
    expect_marker("phone-state", "ready\n");
    expect_marker("bridge-heartbeat", "100\n");
    now_ms += 999;
    assert(!live_packet(5, ready, 4) && phone_ready_since == 100000);
    assert(!live_packet(5, gone, 4) && !carplay_ready);
    health_tick();
    expect_marker("phone-state", "ready\n");
    now_ms++;
    health_tick();
    expect_marker("phone-state", "waiting\n");
    expect_marker("bridge-heartbeat", "101\n");
}

static void test_sdl_reads_and_shutdown_hash(void)
{
    int pair[2];
    assert(socketpair(AF_UNIX, SOCK_STREAM, 0, pair) == 0);
    link_fd = pair[0];
    const unsigned char start[] = {0x40,7,2,8, 0,0,0,4, 0,0,0,1, 1,2,3,4};
    for (size_t i = 0; i < sizeof(start); i++) {
        assert(write(pair[1], start + i, 1) == 1);
        assert(read_pending(0) == 0);
        if (i + 1 < sizeof(start))
            assert(!session && rx_len == i + 1);
    }
    assert(session == 8 && have_rpc_hash && !memcmp(rpc_hash, start + 12, 4) && !rx_len);
    assert(tx_head && tx_head->data[1] == 7);
    clear_tx();
    video_ack = 1;
    const unsigned char ack[] = {0x40,7,5,8, 0,0,0,0, 0,0,0,2};
    assert(write(pair[1], ack, sizeof(ack)) == sizeof(ack));
    end_rpc_service();
    assert(end_rpc_ack && !ending_rpc && !ccu_failed);
    unsigned char wire[32];
    assert(recv(pair[1], wire, sizeof(wire), MSG_DONTWAIT) == sizeof(wire));
    assert(wire[1] == 11 && wire[17] == 7);
    for (size_t i = 0; i < sizeof(wire); i += 16)
        assert(wire[i+2] == 4 && wire[i+3] == 8 && !memcmp(wire+i+12, rpc_hash, 4));
    close(pair[1]);
    assert(read_pending(0) == -1);
    close(pair[0]);
}

static void test_late_rpc_replies(void)
{
    link_fd = open("/dev/null", O_RDWR);
    version = 5;
    session = registered = video_ack = 1;
    unsigned char control[] = {0x50,7,3,1, 0,0,0,0, 0,0,0,0};
    process_frame(control, sizeof control);
    control[2] = 5;
    process_frame(control, sizeof control);
    unsigned char reply[] = {0x10,0,0,1, 0,0,0,1, 0,0,0,2, '{','}'};
    log_rpc(reply, sizeof reply);
    reply[3] = 2;
    log_rpc(reply, sizeof reply);
    assert(registered && video_ack && !ccu_failed && !tx_head && !end_rpc_ack);
    close(link_fd);
}

static void test_v5_shutdown_hash(void)
{
    link_fd = open("/dev/null", O_RDWR);
    version = 5;
    session = 8;
    v5_hash = 0x87654321U;
    assert(!end_service(11) && !end_service(7));
    struct tx_item *video = tx_head, *rpc = tx_tail;
    assert(video && rpc && video->next == rpc && video->size == 12);
    assert(video->data[1] == 11 && rpc->data[1] == 7);
    assert(be32(video->data + 8) == v5_hash && be32(rpc->data + 8) == v5_hash);
    struct sdl_tags tags = {0};
    assert(sdl_read_tags(rpc->data + 12, rpc->size - 12, &tags));
    assert(tags.has_hash && tags.hash == v5_hash);
    clear_tx();
    close(link_fd);
}

static void test_aa_link_and_disconnect(void)
{
    for (unsigned mode = 1; mode <= 2; mode++) {
        for (unsigned check = 0; check <= 1; check++) {
            aa_mode = mode;
            aa_peer = "02:00:00:00:00:AB";
            struct ipc_client *client = &clients[0];
            client->fd = open("/dev/null", O_RDWR);
            assert(client->fd >= 0);
            client->type = 5;
            if (check)
                marker(AA_SESSION_NAME, "[640,360,40,40,20,20]\n");
            else
                unmark(AA_SESSION_NAME);
            assert(aa_start(client, check) == 0 && client->out_used == 60);
            const unsigned words[] = {0x55aa55aa, 44, 9, check ? ~9U : 0, 36, 200, mode,
                                      check ? 640U : 624U, check ? 360U : 352U, 30};
            for (unsigned i = 0; i < 10; i++)
                assert(le32(client->out + 4 * i) == words[i]);
            assert(!memcmp(client->out + 40, mode == 2 ? aa_peer : (const char[17]){0}, 17));
            aa_start_pending = aa_sps_ready = carplay_ready = 1;
            close_client(client);
            assert(!carplay_ready && !aa_start_pending && !aa_sps_ready);
            assert(client->fd == -1 && !client->out_used && !aa_initial_focus_allowed);
        }
    }
}

static void test_listen_and_phone_registration(void)
{
    assert(!setenv("YAMAHA_CARPLAY_SOCKET", "phone.sock", 1));
    assert(live_init() == 0);
    struct stat st;
    assert(!stat("phone.sock", &st) && S_ISSOCK(st.st_mode) && (st.st_mode & 0777) == 0600);
    int peer = socket(AF_UNIX, SOCK_STREAM, 0);
    struct sockaddr_un addr = {.sun_family = AF_UNIX, .sun_path = "phone.sock"};
    assert(peer >= 0 && !connect(peer, (void *)&addr, sizeof(addr)));
    assert(wait_live() == 0);
    unsigned char registration[20] = {0};
    ipc_put32(registration, 0x55aa55aa);
    ipc_put32(registration + 4, 4);
    ipc_put32(registration + 8, 0xf1);
    ipc_put32(registration + 12, ~0xf1U);
    ipc_put32(registration + 16, 3);
    assert(write(peer, registration, 19) == 19 && !live_pending());
    assert(clients[0].used == 19 && !marked("phone-generation"));
    assert(write(peer, registration + 19, 1) == 1 && !live_pending());
    assert(!clients[0].used && clients[0].type == 3 && marked("phone-generation"));
    assert(!bt_handover_child);
    close(peer);
    assert(!live_pending() && clients[0].fd == -1);
    close(ipc_listener);
    close(ipc_lock);
}

static void test_diagnostic_rpc_and_performance_counters(void)
{
    link_fd = open("/dev/null", O_WRONLY);
    assert(link_fd >= 0);
    const unsigned char json[] = "{}";
    for (unsigned fn = 0; fn < 22; fn++) {
        diagnostic_rpc(fn, json, 2);
        if (fn == 2 || fn == 13 || fn == 18 || fn == 19 || fn == 20) {
            assert(tx_head && be32(tx_head->data + 12) == fn);
            assert(be32(tx_head->data + 20) == 2 && !memcmp(tx_head->data + 24, json, 2));
        } else {
            assert(!tx_head);
        }
        clear_tx();
    }
    diagnostic_rpc(13, json, 1);
    diagnostic_rpc(13, (const unsigned char *)"[]", 2);
    assert(!tx_head);
    long before = ftell(log_file);
    video_stats();
    now_ms += 999;
    video_stats();
    assert(ftell(log_file) == before);
    video_tx_count = 4;
    video_tx_bytes = 1024;
    video_ack_count = 3;
    now_ms++;
    video_stats();
    assert(!fseek(log_file, before, SEEK_SET));
    char line[512];
    assert(fgets(line, sizeof(line), log_file) && strstr(line, "frames=4 bytes=1024 acks=3"));
    close(link_fd);
}

static void test_aa_focus_controls_queued_video(void)
{
    unsigned char video[] = {5,0,0,0, 1,0,0,0, 0,0,0,1,0x65};
    aa_mode = 1;
    aa_sps_ready = carplay_ready = 1;
    aa_video_focus = 1;
    assert(!aa_video(video, sizeof(video)) && aa_video_focus == 1 && carplay_ready);
    aa_video_focus = 2;
    assert(!aa_video(video, sizeof(video)) && aa_video_focus == 0);
    aa_sps_ready = 0;
    assert(!aa_video(video, sizeof(video)) && !carplay_ready && !live_synced);
}

static void test_signal_stops_transport(void)
{
    char *args[] = {"bridge", NULL};
    assert(bridge_program(1, args) == 2);
    int p[2];
    assert(!pipe(p));
    link_fd = p[1];
    assert(!write_all("probe", 5));
    char data[5];
    assert(read(p[0], data, 5) == 5 && !memcmp(data, "probe", 5));
    on_signal(SIGTERM);
    assert(stopped && write_all("other", 5) == -1);
    close(link_fd);
    assert(!read(p[0], data, 5));
    close(p[0]);
}

/* The receiver sends Annex B inside an IPC video envelope. */
static void picture(const unsigned char *nal, size_t size)
{
    unsigned char packet[64] = {0};
    assert(size <= sizeof(packet) - 8);
    ipc_put32(packet, size);
    ipc_put32(packet + 4, 1);
    memcpy(packet + 8, nal, size);
    assert(!live_packet(6, packet, size + 8));
}

static const unsigned char full_idr[] = {
    0,0,0,1,0x67,100,0,31, 0,0,0,1,0x68,1, 0,0,0,1,0x65,2
};
static const unsigned char predictive[] = {0,0,0,1,0x61,3};

static struct ipc_client *start_aa_picture(unsigned mode)
{
    aa_mode = mode;
    struct ipc_client *phone = &clients[0];
    phone->type = 5;
    phone->fd = open("/dev/null", O_RDWR);
    assert(phone->fd >= 0);
    link_fd = open("/dev/null", O_WRONLY);
    assert(link_fd >= 0);
    aa_peer = "02:00:00:00:00:AB";
    assert(!aa_start(phone, 1) && aa_first_picture_pending);
    phone->out_used = 0; /* OEM consumed LinkParam. */
    registered = hmi_full = video_allowed = video_ack = 1;
    session = 7;
    picture(predictive, sizeof(predictive));
    assert(!live_synced && aa_first_picture_pending && !startup_refresh_at);
    picture(full_idr, sizeof(full_idr));
    assert(tx_head && live_synced && !aa_first_picture_pending && startup_refresh_at == now_ms + 500);
    clear_tx();
    return phone;
}

static void supplemental_refresh(unsigned mode)
{
    struct ipc_client *phone = start_aa_picture(mode);
    now_ms += 499;
    assert(!request_keyframe() && !phone->out_used);
    now_ms++;
    last_ccu_rx = now_ms;
    connection_tick();
    assert(!refresh_requested && startup_refresh_at == now_ms);
    assert(!request_keyframe() && phone->out_used == 28 && aa_refresh_waiting_idr);
    assert(le32(phone->out+8) == 9 && le32(phone->out+24) == 12 && !idr_wait_since);
    now_ms += 12000;
    last_ccu_rx = now_ms;
    connection_tick();
    assert(!request_keyframe() && phone->out_used == 28 && !marked("phone-restart"));
    picture(predictive, sizeof(predictive));
    assert(tx_head && aa_refresh_waiting_idr && live_synced);
    clear_tx();
    picture(full_idr + 14, sizeof(full_idr) - 14);
    assert(!aa_refresh_waiting_idr && !startup_refresh_at && tx_head);
    assert(tx_head->size == 12 + sizeof(full_idr) && !memcmp(tx_head->data + 12, full_idr, sizeof(full_idr)));
    invalidate_video();
    picture(full_idr, sizeof(full_idr));
    assert(live_synced && !startup_refresh_at); /* Same phone, new video sync. */
    clear_tx();
    close_client(phone);
    close(link_fd);
}

static void test_usb_refresh(void) { supplemental_refresh(1); }
static void test_wireless_refresh(void) { supplemental_refresh(2); }

static void test_refresh_cancellation(void)
{
    struct ipc_client *phone = start_aa_picture(1);
    now_ms += 500;
    hmi_full = 0;
    assert(!request_keyframe() && !phone->out_used);
    hmi_full = 1;
    aa_video_focus = 1;
    assert(!request_keyframe() && !phone->out_used);
    forward_button(6, 0);
    assert(!startup_refresh_at && !aa_refresh_waiting_idr && refresh_requested);
    assert(!request_keyframe() && phone->out_used == 28 && idr_wait_since == now_ms);
    invalidate_video();
    assert(!idr_wait_since && !refresh_requested);
    close_client(phone);
    close(link_fd);
}

static void test_optional_refresh_preserves_full_queue(void)
{
    struct ipc_client *phone = start_aa_picture(2);
    now_ms += 500;
    size_t queued = (sizeof(phone->out) / 28) * 28;
    for (size_t i = 0; i < queued; i += 28)
        forward_button(1 + (i / 28) % 5, 0);
    assert(phone->out_used == queued);
    unsigned char saved[sizeof(phone->out)];
    memcpy(saved, phone->out, queued);
    int fd = phone->fd;
    int rc = request_keyframe();
    assert(phone->fd == fd && phone->out_used == queued && carplay_ready && live_synced);
    assert(rc == 0);
    assert(!memcmp(phone->out, saved, queued));
    assert(!aa_refresh_waiting_idr && !idr_wait_since);
    /* The socket can accept a prefix ending in the middle of a command. */
    size_t needed = 28 - (sizeof(phone->out) - queued);
    phone->out_sent = needed - 1; /* 27 bytes free across both ends. */
    for (unsigned tick = 0; tick < 3; tick++) {
        now_ms++;
        assert(!request_keyframe() && phone->fd == fd && !aa_refresh_waiting_idr);
        assert(phone->out_sent == needed - 1 && phone->out_used == queued);
        assert(!memcmp(phone->out, saved, queued));
    }
    phone->out_sent++; /* Exactly 28 bytes free. */
    assert(!request_keyframe() && phone->fd == fd && aa_refresh_waiting_idr);
    assert(!phone->out_sent && phone->out_used == sizeof(phone->out));
    assert(!memcmp(phone->out, saved + needed, queued - needed));
    const unsigned char *refresh = phone->out + queued - needed;
    assert(le32(refresh) == 0x55aa55aa && le32(refresh + 8) == 9 && le32(refresh + 24) == 12);
    assert(!idr_wait_since);
    phone->out_used = 0; /* OEM consumed the remaining controls and refresh. */
    assert(!request_keyframe() && !phone->out_used);
    picture(predictive, sizeof(predictive));
    assert(tx_head && tx_head->video && !marked("phone-restart"));
    clear_tx();
    close_client(phone);
    close(link_fd);
}

static void test_deferred_refresh_on_socket(void)
{
    assert(!setenv("YAMAHA_CARPLAY_SOCKET", "phone.sock", 1));
    assert(!live_init());
    struct ipc_client *phone = start_aa_picture(2);
    int pair[2], send_buffer = 2048;
    assert(!socketpair(AF_UNIX, SOCK_STREAM, 0, pair));
    assert(!setsockopt(pair[0], SOL_SOCKET, SO_SNDBUF, &send_buffer, sizeof(send_buffer)));
    close(phone->fd);
    phone->fd = pair[0];
    phone->data = malloc(MAX_FRAME + 16);
    assert(phone->data);
    size_t queued = (sizeof(phone->out) / 28) * 28;
    for (size_t i = 0; i < queued; i += 28)
        forward_button(1 + (i / 28) % 5, 0);
    assert(phone->out_used == queued);
    unsigned char expected[sizeof(phone->out)];
    memcpy(expected, phone->out, queued);
    now_ms += 500;
    assert(!live_pending() && !aa_refresh_waiting_idr);
    assert(phone->out_sent > 0 && phone->out_sent < queued);
    unsigned char wire[sizeof(phone->out) + 28];
    size_t received = 0;
    while (received < queued + 28) {
        ssize_t n = recv(pair[1], wire + received, sizeof(wire) - received, MSG_DONTWAIT);
        assert(n > 0);
        received += (size_t)n;
        assert(!live_pending() && phone->fd == pair[0] && aa_refresh_waiting_idr);
    }
    assert(received == queued + 28 && !memcmp(wire, expected, queued));
    assert(le32(wire + queued) == 0x55aa55aa && le32(wire + queued + 24) == 12);
    assert(!live_pending() && !phone->out_used);
    assert(recv(pair[1], wire, 1, MSG_DONTWAIT) < 0 && errno == EAGAIN);
    assert(carplay_ready && live_synced && !idr_wait_since);
    close_client(phone);
    close(pair[1]);
    close(ipc_listener);
    close(ipc_lock);
    close(link_fd);
}

static void test_deferred_refresh_after_queue_drains(void)
{
    struct ipc_client *phone = start_aa_picture(1);
    now_ms += 500;
    phone->out_used = sizeof(phone->out);
    assert(!request_keyframe() && !aa_refresh_waiting_idr);
    phone->out_used = 0;
    assert(!request_keyframe() && phone->out_used == 28 && aa_refresh_waiting_idr);
    assert(le32(phone->out + 24) == 12 && !idr_wait_since);
    assert(!request_keyframe() && phone->out_used == 28);
    close_client(phone);
    close(link_fd);
}

static void test_home_supersedes_deferred_refresh(void)
{
    struct ipc_client *phone = start_aa_picture(1);
    now_ms += 500;
    phone->out_used = sizeof(phone->out);
    assert(!request_keyframe());
    forward_button(6, 0);
    phone->out_used = 0;
    assert(!request_keyframe() && phone->out_used == 28 && idr_wait_since == now_ms);
    assert(!aa_refresh_waiting_idr && refresh_requested);
    picture(full_idr, sizeof(full_idr));
    now_ms += 2001;
    assert(!request_keyframe() && phone->out_used == 28 && !refresh_requested);
    clear_tx();
    close_client(phone);
    close(link_fd);
}

static void test_disconnect_cancels_deferred_refresh(void)
{
    struct ipc_client *phone = start_aa_picture(2);
    now_ms += 500;
    phone->out_used = sizeof(phone->out);
    assert(!request_keyframe());
    close_client(phone);
    close(link_fd);
    phone = start_aa_picture(1);
    now_ms += 499;
    assert(!request_keyframe() && !phone->out_used);
    now_ms++;
    assert(!request_keyframe() && phone->out_used == 28 && aa_refresh_waiting_idr);
    close_client(phone);
    close(link_fd);
}

static void test_focus_yield_cancels_deferred_refresh(void)
{
    assert(!setenv("YAMAHA_CARPLAY_SOCKET", "phone.sock", 1));
    assert(!live_init());
    struct ipc_client *phone = start_aa_picture(1);
    int pair[2];
    assert(!socketpair(AF_UNIX, SOCK_STREAM, 0, pair));
    close(phone->fd);
    phone->fd = pair[0];
    phone->data = malloc(MAX_FRAME + 16);
    assert(phone->data);
    phone->out_used = sizeof(phone->out);
    phone->out_since = now_ms;
    now_ms += 500;
    assert(!request_keyframe() && !aa_refresh_waiting_idr);
    unsigned char yield[28] = {0};
    ipc_put32(yield, 0x55aa55aa);
    ipc_put32(yield + 4, 12);
    ipc_put32(yield + 8, 9);
    ipc_put32(yield + 12, ~9U);
    ipc_put32(yield + 16, 4);
    ipc_put32(yield + 20, 12);
    ipc_put32(yield + 24, 3);
    assert(write(pair[1], yield, sizeof(yield)) == sizeof(yield));
    assert(!live_pending() && aa_video_focus == 1 && !startup_refresh_at);
    /* Getting the screen back in the same phone session must not replay the request. */
    aa_video_focus = 0;
    picture(full_idr, sizeof(full_idr));
    assert(live_synced && !request_keyframe() && !aa_refresh_waiting_idr && !phone->out_used);
    clear_tx();
    close_client(phone);
    close(pair[1]);
    close(ipc_listener);
    close(ipc_lock);
    close(link_fd);
}

static void test_refresh_does_not_cross_sessions(void)
{
    struct ipc_client *phone = start_aa_picture(1);
    now_ms += 500;
    registered = 0;
    assert(!request_keyframe() && !phone->out_used && !aa_refresh_waiting_idr);
    registered = 1;
    video_ending = 1;
    assert(!request_keyframe() && !phone->out_used);
    video_ending = 0;
    video_ack = 0;
    assert(!request_keyframe() && !phone->out_used);
    video_ack = 1;
    assert(!request_keyframe() && aa_refresh_waiting_idr);
    close_client(phone);
    assert(!aa_refresh_waiting_idr && !startup_refresh_at && !live_synced);
    close(link_fd);
    phone = start_aa_picture(2);
    assert(startup_refresh_at == now_ms + 500);
    invalidate_video();
    assert(!startup_refresh_at && !aa_refresh_waiting_idr);
    close_client(phone);
    close(link_fd);
}

static void test_refresh_fits_exactly(void)
{
    struct ipc_client *phone = start_aa_picture(1);
    now_ms += 500;
    size_t start = sizeof(phone->out) - 28;
    phone->out_used = start;
    assert(!request_keyframe() && aa_refresh_waiting_idr);
    assert(phone->out_used == sizeof(phone->out) && le32(phone->out + start + 24) == 12);
    assert(!startup_refresh_at && !idr_wait_since);
    /* Home explicitly requests decoder synchronization. It still uses the
     * normal receiver recovery contract if the queue cannot accept it. */
    forward_button(6, 0);
    assert(!aa_refresh_waiting_idr && refresh_requested);
    assert(request_keyframe() == -1 && phone->fd == -1);
    close(link_fd);
}

/* A raw pseudo-terminal models only the CCU byte stream. */
static int open_ccu_with_stale_reply(void)
{
    int master = posix_openpt(O_RDWR | O_NOCTTY | O_NONBLOCK);
    assert(master >= 0 && !grantpt(master) && !unlockpt(master));
    device_path = ptsname(master);
    assert(device_path);
    int slave = open(device_path, O_RDWR | O_NOCTTY);
    struct termios settings;
    assert(slave >= 0 && !tcgetattr(slave, &settings));
    cfmakeraw(&settings);
    assert(!tcsetattr(slave, TCSANOW, &settings));
    const unsigned char stale[] = {0x40,7,2,99, 0,0,0,4, 0,0,0,1, 9,9,9,9};
    assert(write(master, stale, sizeof(stale)) == sizeof(stale));
    struct pollfd ready = {slave, POLLIN, 0};
    assert(poll(&ready, 1, 1000) == 1);
    connection_tick();
    close(slave);
    assert(link_fd >= 0 && !read_pending(0) && !session && !have_rpc_hash);
    assert(tx_head && tx_head == tx_tail && tx_head->data[0] == 0x10 && tx_head->data[2] == 1);
    return master;
}

static void test_recover_and_send_new_picture(void)
{
    struct ipc_client *phone = &clients[0];
    phone->fd = open("/dev/null", O_RDWR);
    assert(phone->fd >= 0);
    phone->type = 3;
    int phone_fd = phone->fd;
    link_fd = open("/dev/null", O_RDWR);
    assert(link_fd >= 0);
    registered = hmi_full = carplay_ready = video_ending = 1;
    session = 99;
    video_end_deadline = now_ms + 1;
    last_ccu_rx = now_ms;
    connection_tick();
    assert(video_ending && link_fd >= 0);
    now_ms++;
    connection_tick();
    expect_marker("ccu-recover", "video_end_timeout");
    assert(link_fd == -1 && !session && !video_ending && !registered);
    assert(carplay_ready && phone->fd == phone_fd && !marked("phone-restart"));

    now_ms = retry_at;
    unmark("ccu-recover");
    int master = open_ccu_with_stale_reply();
    const unsigned char fresh[] = {0x40,7,2,8, 0,0,0,4, 0,0,0,1, 1,2,3,4};
    assert(write(master, fresh, sizeof(fresh)) == sizeof(fresh));
    assert(!read_pending(1000) && session == 8 && !memcmp(rpc_hash, fresh+12, 4));
    assert(tx_tail && be32(tx_tail->data+12) == 1); /* RegisterAppInterface */
    clear_tx();
    unsigned char rpc[96] = {0};
    const char *messages[] = {"{\"success\":true}", "{\"hmiLevel\":\"FULL\"}"};
    const unsigned functions[] = {0x10000001, 0x20008000};
    for (unsigned i = 0; i < 2; i++) {
        size_t n = strlen(messages[i]);
        put32(rpc, functions[i]);
        put32(rpc+4, i == 0 ? 1 : 0);
        put32(rpc+8, n);
        memcpy(rpc+12, messages[i], n);
        log_rpc(rpc, 12+n);
    }
    assert(registered && hmi_full && video_requested && tx_tail->data[1] == 11);
    clear_tx();
    unsigned char video_start_ack[] = {0x40,11,2,8, 0,0,0,0, 0,0,0,2};
    process_frame(video_start_ack, sizeof(video_start_ack));
    picture(full_idr, sizeof(full_idr));
    assert(tx_head && tx_head->video && tx_head->data[3] == 8);
    flush_tx();
    unsigned char wire[12+sizeof(full_idr)];
    assert(read(master, wire, sizeof(wire)) == sizeof(wire));
    assert(wire[1] == 11 && wire[3] == 8 && !memcmp(wire+12, full_idr, sizeof(full_idr)));
    assert(phone->fd == phone_fd && carplay_ready && live_synced);
    close_client(phone);
    close(master);
    close(link_fd);
}

static void test_video_start_retry_budget(void)
{
    unsigned char refused[] = {0x40,11,3,1, 0,0,0,0, 0,0,0,0};
    link_fd = open("/dev/null", O_RDWR);
    version = 4;
    session = registered = video_allowed = 1;
    for (unsigned i = 1; i <= 3; i++) {
        maybe_start_video();
        assert(video_requested && tx_tail && tx_tail->data[2] == 1);
        clear_tx();
        process_frame(refused, sizeof refused);
        assert(!video_requested && video_start_failures == i);
        now_ms += 2000;
    }
    maybe_start_video();
    assert(!video_requested && !tx_head && !ccu_failed && registered);
    const char json[] = "{\"hmiLevel\":\"LIMITED\"}";
    unsigned char rpc[12 + sizeof(json)] = {0};
    put32(rpc, (2U << 28) | 32768);
    put32(rpc + 8, sizeof(json) - 1);
    memcpy(rpc + 12, json, sizeof(json) - 1);
    video_allowed = 0;
    log_rpc(rpc, sizeof(rpc) - 1);
    assert(video_requested && video_start_failures == 0);
    clear_tx();
    close(link_fd);
}

static void test_large_video_and_backpressure(void)
{
    static unsigned char picture[160 * 1024];
    link_fd = open("/dev/null", O_RDWR);
    version = 5;
    session = 1;
    video_mtu = 1024;
    assert(!send_frame(5, 0, 0, 0, 1, NULL, 0));
    assert(!send_video(picture, sizeof picture));
    struct tx_item *item = tx_tail;
    assert(item->data[0] == 0x52 && be32(item->data + 12) == sizeof picture);
    assert(be32(item->data + 16) == 160);
    for (unsigned i = 0; i < 160; i++) {
        unsigned char *part = item->data + 20 + i * (12 + 1024);
        assert(part[0] == 0x53 && part[2] == (i == 159 ? 0 : i + 1));
        assert(be32(part + 4) == 1024 && !memcmp(part + 12, picture + i * 1024, 1024));
    }
    assert(!send_video(picture, sizeof picture) && !send_video(picture, sizeof picture));
    live_synced = 1;
    assert(send_video(picture, sizeof picture) == 1);
    assert(!live_synced && !ccu_failed && tx_head && tx_head == tx_tail && !tx_head->video);
    clear_tx();
    close(link_fd);
}

static void test_cumulative_video_credit(void)
{
    unsigned char ack[16] = {0x40,11,254,1, 0,0,0,4};
    version = 4;
    session = video_ack = video_guard = 1;
    video_guard_sent = video_guard_written = 5;
    const uint32_t numbers[] = {UINT32_MAX - 1, UINT32_MAX - 1, 0, UINT32_MAX, 42, 1};
    const unsigned credits[] = {1, 1, 3, 3, 3, 4};
    for (unsigned i = 0; i < sizeof(numbers) / sizeof(numbers[0]); i++) {
        put32(ack + 12, numbers[i]);
        process_frame(ack, sizeof ack);
        assert(video_guard_acked == credits[i]);
    }
    put32(ack + 4, 0);
    process_frame(ack, 12);
    assert(video_guard_acked == 5);
    version = 5;
    ack[0] = 0x50;
    video_guard_sent = video_guard_written = 6;
    process_frame(ack, 12);
    assert(video_guard_acked == 5 && !uses_video_acks());
}

static void test_clip_boundaries(void)
{
    unsigned char clip[26] = {0};
    ipc_put32(clip + 8, 5);
    ipc_put32(clip + 17, 5);
    memcpy(clip + 12, "\0\0\0\1\x65", 5);
    memcpy(clip + 21, "\0\0\0\1\x61", 5);
    for (size_t n = 0; n <= sizeof(clip); n++)
        assert(validate_clip(clip, n) == (n == 17 ? 1 : n == 26 ? 2 : -1));
    for (unsigned i = 0; i < 4; i++) {
        clip[12+i] ^= 1;
        assert(validate_clip(clip, sizeof(clip)) == -1);
        clip[12+i] ^= 1;
    }
    ipc_put32(clip + 8, 131073);
    assert(validate_clip(clip, sizeof(clip)) == -1);
}

int main(void)
{
    const struct { const char *dir; void (*run)(void); } cases[] = {
        {"rejected-video", test_video_start_retry_budget}, {"large-video", test_large_video_and_backpressure}, {"numeric-credit", test_cumulative_video_credit},
        {"configuration", test_ccu_configuration_and_deadlines}, {"heartbeat", test_phone_phase_and_heartbeat},
        {"credits", test_video_guard_after_focus_resume}, {"sdl", test_sdl_reads_and_shutdown_hash}, {"v5-end", test_v5_shutdown_hash}, {"late-rpc", test_late_rpc_replies}, {"aa", test_aa_link_and_disconnect},
        {"ipc", test_listen_and_phone_registration}, {"rpc", test_diagnostic_rpc_and_performance_counters},
        {"video", test_aa_focus_controls_queued_video}, {"signal", test_signal_stops_transport},
        {"usb-refresh", test_usb_refresh}, {"wifi-refresh", test_wireless_refresh},
        {"cancel-refresh", test_refresh_cancellation}, {"reconnect", test_recover_and_send_new_picture},
        {"full-queue", test_optional_refresh_preserves_full_queue}, {"queue-boundary", test_refresh_fits_exactly},
        {"socket-deferred", test_deferred_refresh_on_socket},
        {"drain-refresh", test_deferred_refresh_after_queue_drains},
        {"home-deferred", test_home_supersedes_deferred_refresh},
        {"disconnect-deferred", test_disconnect_cancels_deferred_refresh},
        {"yield-deferred", test_focus_yield_cancels_deferred_refresh},
        {"session-refresh", test_refresh_does_not_cross_sessions}, {"clip", test_clip_boundaries}
    };
    for (size_t i = 0; i < sizeof(cases) / sizeof(cases[0]); i++) {
        /* A fresh process preserves firmware static initializers for each scenario. */
        pid_t pid = fork();
        assert(pid >= 0);
        if (pid == 0) {
            assert(!mkdir(cases[i].dir, 0700) && !chdir(cases[i].dir));
            runtime_dir = ".";
            live_mode = 1;
            log_file = tmpfile();
            assert(log_file);
            alarm(4);
            cases[i].run();
            fclose(log_file);
            exit(0);
        }
        int status;
        assert(waitpid(pid, &status, 0) == pid && WIFEXITED(status) && WEXITSTATUS(status) == 0);
    }
    return 0;
}
