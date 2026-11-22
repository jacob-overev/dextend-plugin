/* Dextend | Developed by Overev. CCU deadlines run against a controlled clock. */
#define clock_gettime fixture_clock_gettime
#define main bridge_program
#include "../../src/native/probe.c"
#undef main
#undef clock_gettime
#include <assert.h>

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
    assert(offer.version && !strcmp(offer.version, "5.0.0"));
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
    aa_put32(registration, 0x55aa55aa);
    aa_put32(registration + 4, 4);
    aa_put32(registration + 8, 0xf1);
    aa_put32(registration + 12, ~0xf1U);
    aa_put32(registration + 16, 3);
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

static void test_clip_boundaries(void)
{
    unsigned char clip[26] = {0};
    aa_put32(clip + 8, 5);
    aa_put32(clip + 17, 5);
    memcpy(clip + 12, "\0\0\0\1\x65", 5);
    memcpy(clip + 21, "\0\0\0\1\x61", 5);
    for (size_t n = 0; n <= sizeof(clip); n++)
        assert(validate_clip(clip, n) == (n == 17 ? 1 : n == 26 ? 2 : -1));
    for (unsigned i = 0; i < 4; i++) {
        clip[12+i] ^= 1;
        assert(validate_clip(clip, sizeof(clip)) == -1);
        clip[12+i] ^= 1;
    }
    aa_put32(clip + 8, 131073);
    assert(validate_clip(clip, sizeof(clip)) == -1);
}

int main(void)
{
    const struct { const char *dir; void (*run)(void); } cases[] = {
        {"configuration", test_ccu_configuration_and_deadlines}, {"heartbeat", test_phone_phase_and_heartbeat},
        {"credits", test_video_guard_after_focus_resume}, {"sdl", test_sdl_reads_and_shutdown_hash}, {"aa", test_aa_link_and_disconnect},
        {"ipc", test_listen_and_phone_registration}, {"rpc", test_diagnostic_rpc_and_performance_counters},
        {"video", test_aa_focus_controls_queued_video}, {"signal", test_signal_stops_transport},
        {"clip", test_clip_boundaries}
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
