/* Dextend | Developed by Overev. Host-only access to the bridge state machine. */
#define main bridge_program
#include "../../src/native/probe.c"
#undef main
#include <assert.h>

static void control(unsigned service, unsigned info, unsigned peer)
{
    unsigned char frame[12] = {0x40, service, info, peer};
    process_frame(frame, sizeof(frame));
}

static void test_registration(void)
{
    session = 11;
    assert(send_rpc_registration() == 0);
    const unsigned char *frame = tx_head->data;
    assert(frame[0] == 0x41 && frame[1] == 7 && frame[3] == 11);
    assert(be32(frame + 12) == 1 && be32(frame + 16) == 1);
    size_t length = be32(frame + 20);
    assert(length + 24 == tx_head->size);
    const char *json = (const char *)frame + 24;
    assert(json_top_equals(json, length, "appName", "\"Motorize\""));
    assert(json_top_equals(json, length, "appID", "\"7a5f3f258b\""));
    assert(json_top_equals(json, length, "fullAppID", "\"7a5f3f25-8b82-4e0f-a173-80aefee79897\""));
    assert(json_top_equals(json, length, "appHMIType", "[\"NAVIGATION\"]"));
    assert(json_top_equals(json, length, "isMediaApplication", "false"));
    clear_tx();
}

static void test_input_mapping(void)
{
    const unsigned keys[] = {106, 104, 100, 101, 102, 103};
    for (unsigned mode = 0; mode <= 2; mode++) {
        aa_mode = mode;
        clients[0] = (struct ipc_client){.fd = 9, .type = 3};
        clients[1] = (struct ipc_client){.fd = 10, .type = 5};
        struct ipc_client *target = mode ? &clients[1] : &clients[0];
        struct ipc_client *other = mode ? &clients[0] : &clients[1];
        for (unsigned i = 0; i < 6; i++) {
            forward_button(i, 0);
            assert(target->out_used == (mode ? 28 : 56));
            assert(le32(target->out + 8) == (mode ? 9U : 6U));
            assert(le32(target->out + 24) == keys[i]);
            if (!mode)
                assert(le32(target->out + 52) == 105);
            assert(!other->out_used);
            target->out_used = 0;
        }
        refresh_requested = 0;
        forward_button(7, 0);
        assert(!refresh_requested && !target->out_used);
        forward_button(6, 0);
        assert(refresh_requested && !target->out_used);
        clients[0].fd = clients[1].fd = -1;
    }
}

static void test_video_start_prerequisites(void)
{
    for (unsigned flags = 0; flags < 128; flags++) {
        registered = !!(flags & 1);
        hmi_full = !!(flags & 2);
        video_ending = !!(flags & 4);
        ending_rpc = !!(flags & 8);
        video_retry_at = flags & 16 ? UINT64_MAX : 0;
        video_requested = !!(flags & 32);
        video_allowed = !!(flags & 64);
        buttons_requested = 0;
        maybe_start_video();
        if (flags == 65 || flags == 67) {
            assert(tx_tail && tx_tail->data[1] == 11 && tx_tail->data[2] == 1);
            assert(video_requested && buttons_requested == hmi_full);
        } else {
            assert(!tx_head);
        }
        clear_tx();
    }
}

static void rpc_json(unsigned type, unsigned function, unsigned correlation, const char *json)
{
    unsigned char payload[256];
    size_t size = strlen(json);
    assert(size <= sizeof(payload) - 12);
    put32(payload, (type << 28) | function);
    put32(payload + 4, correlation);
    put32(payload + 8, (unsigned)size);
    memcpy(payload + 12, json, size);
    log_rpc(payload, 12 + size);
}

static void test_button_subscriptions(void)
{
    const char *responses[] = {
        "{\"success\":true}",
        "{\"success\":false,\"resultCode\":\"REJECTED\"}",
        "{\"success\":false,\"resultCode\":\"UNSUPPORTED_RESOURCE\"}",
        "{\"other\":{\"success\":true},\"success\":false}",
    };
    for (unsigned i = 0; i < 16; i++) {
        for (unsigned j = 0; j < sizeof(responses) / sizeof(responses[0]); j++) {
            button_accepted = button_finished = 0;
            rpc_json(1, 18, 101 + i, responses[j]);
            assert(button_accepted == (j == 0 ? 1U << i : 0));
            assert(button_finished == (j == 0 || j == 2 || i >= 7 ? 1U << i : 0));
        }
    }
    button_accepted = button_finished = 0;
    rpc_json(1, 18, 100, responses[0]);
    rpc_json(1, 18, 117, responses[0]);
    assert(!button_finished && !button_accepted);

    /* Exhaust all retries and re-enter navigation. Only missing essential keys
     * may get another attempt. An already accepted key remains subscribed. */
    registered = hmi_full = 1;
    memset(button_attempts, 3, sizeof(button_attempts));
    memset(button_retry_at, 0, sizeof(button_retry_at));
    subscribe_buttons();
    assert(button_finished == 0xffffU && !tx_head);
    rpc_json(1, 18, 102, responses[0]);
    hmi_full = 0;
    video_ending = 1;
    rpc_json(2, 32768, 0, "{\"hmiLevel\":\"FULL\"}");
    assert(hmi_full && button_accepted == 2 && button_finished == 0xff82U);
    subscribe_buttons();
    const struct tx_item *item = tx_head;
    for (unsigned i = 0; i < 7; i++) {
        if (i == 1) {
            assert(button_attempts[i] == 3);
            continue;
        }
        assert(item && be32(item->data + 12) == 18 && be32(item->data + 16) == 101 + i);
        assert(button_attempts[i] == 1 && button_retry_at[i] > 0);
        item = item->next;
    }
    assert(!item);
    clear_tx();
    subscribe_buttons();
    assert(!tx_head);
    registered = hmi_full = video_ending = 0;
}

static void test_carplay_h264_levels(void)
{
    const unsigned profiles[] = {66, 77, 100, 110};
    const unsigned levels[] = {10, 29, 30, 31, 32, 40};
    for (unsigned prefix = 3; prefix <= 4; prefix++) {
        for (size_t i = 0; i < sizeof(profiles) / sizeof(profiles[0]); i++) {
            for (size_t j = 0; j < sizeof(levels) / sizeof(levels[0]); j++) {
                unsigned char frame[12] = {0};
                frame[prefix - 1] = 1;
                frame[prefix] = 0x67;
                frame[prefix + 1] = profiles[i];
                frame[prefix + 3] = levels[j];
                memcpy(frame + prefix + 4, "\0\0\1\x65", 4);
                int rejected = profiles[i] != 100 || levels[j] > 31;
                unsigned char expected[sizeof(frame)];
                memcpy(expected, frame, sizeof(frame));
                if (!rejected && levels[j] == 30)
                    expected[prefix + 3] = 31;
                source_guard_blocked = 0;
                carplay_ready = 1;
                stabilize_h264_level(frame, prefix + 8);
                assert(source_guard_blocked == rejected && carplay_ready == !rejected);
                assert(!memcmp(frame, expected, sizeof(frame)));
            }
        }
    }
    source_guard_blocked = carplay_ready = 0;
}

static void test_guard(unsigned mode, unsigned capacity)
{
    const unsigned char frame[] = {0, 0, 0, 1, 0x65};
    aa_mode = mode;
    video_guard = 1;
    session = 7;
    video_ending = 0;
    video_requested = 1;
    video_ack = 0;
    control(11, 2, session);
    for (unsigned i = 0; i < capacity; i++) {
        assert(!send_video(frame, sizeof(frame)));
        assert(video_guard_sent == i + 1);
    }
    assert(send_video(frame, sizeof(frame)) == 1);
    assert(video_guard_blocked && video_guard_sent == capacity);
    control(11, 254, session); /* No packet has been written yet. */
    assert(video_guard_acked == 0);
    clear_tx();
    video_guard_written = capacity;
    control(11, 254, session + 1);
    assert(video_guard_acked == 0);
    for (unsigned i = 1; i <= capacity; i++) {
        control(11, 254, session);
        assert(video_guard_acked == i);
        assert(video_guard_blocked == (i < capacity));
    }
    assert(!live_synced);
    control(11, 254, session);
    assert(video_guard_acked == capacity);
    assert(!send_video(frame, sizeof(frame)) && tx_head);
    clear_tx();
}

static void test_invalidate_only_unsent_video(void)
{
    static const unsigned char large[65536] = {0x61};
    unsigned char payload = 0x61;
    video_guard = 0;
    assert(!send_frame(4, 1, 11, 0, 7, large, sizeof(large)));
    flush_tx();
    assert(tx_head && tx_head->offset == 65536);
    assert(!send_frame(4, 1, 7, 0, 7, &payload, 1));
    assert(!send_frame(4, 1, 11, 0, 7, &payload, 1));
    invalidate_video();
    assert(tx_head->offset == 65536 && tx_head->video);
    assert(tx_head->next == tx_tail && !tx_tail->video && !tx_tail->next);
    assert(tx_bytes == sizeof(large) + 12 + 13);
    flush_tx();
    assert(!tx_bytes && !tx_head && !tx_tail);
}

static void test_annex_b_parameter_cache(void)
{
    const unsigned char prefixed[] = {0, 0, 0, 1, 0x67, 100, 0, 31, 0, 0, 1, 0x68, 0xab};
    const unsigned char idr[] = {0, 0, 1, 0x65, 0x42};
    video_guard = 0;
    source_pps_size = source_sps_size = 0;
    assert(send_source_idr(idr, sizeof(idr)) == 1 && !tx_head);
    cache_source_parameters(prefixed, 8);
    assert(send_source_idr(idr, sizeof(idr)) == 1 && !tx_head);
    cache_source_parameters(prefixed + 8, sizeof(prefixed) - 8);
    assert(send_source_idr(idr, sizeof(idr)) == 0);
    assert(tx_head->size == 12 + sizeof(prefixed) + sizeof(idr));
    assert(!memcmp(tx_head->data + 12, prefixed, sizeof(prefixed)));
    assert(!memcmp(tx_head->data + 12 + sizeof(prefixed), idr, sizeof(idr)));
    clear_tx();
}

static void test_video_service_transitions(void)
{
    session = 9;
    for (unsigned info = 2; info <= 6; info++) {
        video_requested = 1;
        video_ack = info >= 4;
        video_retry_at = 0;
        video_ending = info >= 4;
        ccu_failed = 0;
        control(11, info, 8);
        assert(!ccu_failed && video_retry_at == 0 && video_ack == (info >= 4) && !tx_head);
        control(11, info, 9);
        if (info == 2) {
            assert(video_ack && !video_retry_at);
        } else if (info <= 5) {
            assert(!video_ack && !video_requested && video_retry_at);
            if (info == 4) {
                assert(tx_head && tx_head->data[2] == 5 && tx_head->data[3] == session);
            } else {
                assert(!tx_head);
            }
        } else {
            assert(ccu_failed);
        }
        clear_tx();
    }
    ccu_failed = 0;
    video_ending = 0;
}

static void test_ccu_recovery_preserves_phone(void)
{
    const unsigned expected_delay[] = {2000, 4000, 8000, 16000, 32000, 32000, 32000};
    retry_delay = 1000;
    carplay_ready = 1;
    for (size_t i = 0; i < sizeof(expected_delay) / sizeof(expected_delay[0]); i++) {
        link_fd = open("/dev/null", O_WRONLY);
        assert(link_fd >= 0);
        registered = hmi_full = session = video_requested = video_ack = have_rpc_hash = 1;
        assert(!send_frame(4, 1, 7, 0, 1, NULL, 0));
        uint64_t before = mono_ms() + retry_delay;
        recover_ccu("disconnected");
        assert(carplay_ready && !registered && !hmi_full && !session && !have_rpc_hash);
        assert(!video_ack && !video_requested && !tx_head && link_fd == -1);
        assert(retry_delay == expected_delay[i] && retry_at >= before);
    }
}

static void test_diagnostic_pairing_ui(void)
{
    for (unsigned flags = 0; flags < 8; flags++) {
        assert(!setenv("YAMAHA_PAIRING_UI_TEST", flags & 1 ? "1" : "0", 1));
        carplay_ready = !!(flags & 2);
        clients[0] = (struct ipc_client){.fd = 9, .type = flags & 4 ? 3U : 5U};
        int rc = diagnostic_show_ui();
        if (flags == 7) {
            assert(rc == 0 && clients[0].out_used == 28);
            const unsigned words[] = {0x55aa55aa, 12, 6, ~6U, 4, 12, 410};
            for (unsigned i = 0; i < 7; i++)
                assert(le32(clients[0].out + i * 4) == words[i]);
        } else {
            assert(rc == -1 && !clients[0].out_used);
        }
    }
    clients[0].fd = -1;
    clients[0].out_used = 0;
    assert(diagnostic_show_ui() == -1);
    unsetenv("YAMAHA_PAIRING_UI_TEST");
    carplay_ready = 0;
}

static void test_handover_classification(void)
{
    unsigned char data[32] = {24,0,0,0, 12,0,0,0, 4,0,0,0};
    memcpy(data + 12, "a2:3B:45:cd:Ef:01", 17);
    /* The factory protocol leaves three bytes of padding after the address. */
    memset(data + 29, 0xff, 3);
    assert(!strcmp(ipc_bluetooth_handover(3, data, 32), "disable_bluetooth_request"));
    assert(!strcmp(ipc_bluetooth_handover(5, data, 32), "not_matched"));
    for (size_t n = 0; n < 32; n++)
        assert(!strcmp(ipc_bluetooth_handover(3, data, n), "not_matched"));
    for (unsigned i = 0; i < 12; i++) {
        data[i] ^= 1;
        assert(!strcmp(ipc_bluetooth_handover(3, data, 32), "not_matched"));
        data[i] ^= 1;
    }
    for (unsigned i = 12; i < 29; i++) {
        unsigned char saved = data[i];
        data[i] = 'x';
        assert(!strcmp(ipc_bluetooth_handover(3, data, 32), "invalid_device_id"));
        data[i] = saved;
    }
}

static void test_wifi_routing(void)
{
    const unsigned char msg[] = {
        0xaa,0x55,0xaa,0x55, 9,0,0,0, 6,0,0,0, 0xf9,0xff,0xff,0xff,
        1,0,0,0, 102,0,0,0, 0x42
    };
    iap2_wifi_router_test = 1;
    for (unsigned direction = 0; direction < 2; direction++) {
        struct ipc_client *source = &clients[0], *destination = &clients[1];
        source->type = direction ? 32 : 3;
        source->fd = 9;
        destination->type = direction ? 3 : 32;
        destination->fd = -1;
        destination->out_used = 0;
        /* The first packet waits for a peer. An arriving peer must receive it
         * before the second packet, including the original packet headers. */
        route_iap2_wifi(source, 6, msg + 16, sizeof(msg) - 16);
        destination->fd = 10;
        unsigned char second[sizeof(msg)];
        memcpy(second, msg, sizeof(second));
        second[sizeof(second)-1] = 0x43;
        route_iap2_wifi(source, 6, second + 16, sizeof(second) - 16);
        iap2_route_tick();
        assert(destination->out_used == 2 * sizeof(msg));
        assert(!memcmp(destination->out, msg, sizeof(msg)));
        assert(!memcmp(destination->out + sizeof(msg), second, sizeof(second)));
        iap2_route_tick();
        assert(destination->out_used == 2 * sizeof(msg));
        destination->out_used = 0;
        route_iap2_wifi(source, 9, msg + 16, sizeof(msg) - 16);
        assert(!destination->out_used);
        route_iap2_wifi(source, 6, msg + 16, sizeof(msg) - 16);
        assert(destination->out_used == sizeof(msg));
    }
    clients[0].fd = clients[1].fd = -1;
}

static void test_wireless_watchdog_clock_boundaries(void)
{
    runtime_dir = ".";
    marker("phone-mode", "wired\n");
    wireless_video_watchdog = 1;
    carplay_ready = 1;
    source_video_at = 1000;
    source_probe_at = 0;
    wireless_source_tick(9000);
    assert(carplay_ready && !source_probe_at && !marked("phone-restart"));
    marker("phone-mode", "wireless\n");
    video_allowed = video_ack = 1;
    video_ending = aa_mode = 0;
    wireless_source_tick(2999);
    assert(!source_probe_at);
    wireless_source_tick(3000);
    assert(source_probe_at == 3000 && carplay_ready);
    wireless_source_tick(10999);
    assert(carplay_ready && !marked("phone-restart"));
    wireless_source_tick(11000);
    assert(!source_probe_at && !carplay_ready && marked("phone-restart"));
    unmark("phone-restart");
}

static void test_selection_records(void)
{
    const char *valid[] = {"aa-usb\n", "aa-wireless\n02:00:00:00:00:AB\n", "carplay\n"};
    const unsigned modes[] = {1, 2, 0};
    const char *acks[] = {"aa-usb\n", "aa-wireless\n", "carplay\n"};
    uint64_t tick = 1000;
    runtime_dir = ".";
    phone_auto = 1;
    for (unsigned i = 0; i < 3; i++) {
        marker("phone-selection", valid[i]);
        auto_phone_tick(tick += 250);
        char ack[32] = {0};
        FILE *f = fopen("phone-selected", "r");
        assert(f && fgets(ack, sizeof(ack), f) && fclose(f) == 0);
        assert(aa_mode == modes[i] && !strcmp(ack, acks[i]));
        if (aa_mode == 2)
            assert(!strcmp(aa_peer, "02:00:00:00:00:AB"));
        unmark("phone-selected");
    }
    /* A torn or concatenated record must preserve the current session. */
    const char bad_wired[] = "aa-usb\n\0extra";
    const char bad_peer[] = "aa-wireless\n02:00:00:00:00:\0B\n";
    const struct { const char *data; size_t n; } invalid[] = {
        {"", 0}, {"aa-usb", 6}, {"aa-usb\nextra", 12}, {bad_wired, sizeof(bad_wired)-1},
        {bad_peer, sizeof(bad_peer)-1}
    };
    for (size_t i = 0; i < sizeof(invalid) / sizeof(invalid[0]); i++) {
        FILE *f = fopen("phone-selection", "wb");
        assert(f && fwrite(invalid[i].data, 1, invalid[i].n, f) == invalid[i].n && !fclose(f));
        auto_phone_tick(tick += 250);
        assert(aa_mode == 0 && !marked("phone-selected"));
    }
}

int main(void)
{
    log_file = tmpfile();
    assert(log_file);
    live_mode = 1;
    /* The send path only queues. Keep a real fd for recovery to close. */
    link_fd = open("/dev/null", O_WRONLY);
    assert(link_fd >= 0);
    test_registration();
    test_input_mapping();
    test_video_start_prerequisites();
    test_button_subscriptions();
    test_carplay_h264_levels();
    test_guard(0, 4);
    test_guard(1, 12);
    test_guard(2, 12);
    test_invalidate_only_unsent_video();
    test_annex_b_parameter_cache();
    test_video_service_transitions();
    close(link_fd);
    test_ccu_recovery_preserves_phone();
    test_diagnostic_pairing_ui();
    test_handover_classification();
    test_wifi_routing();
    test_wireless_watchdog_clock_boundaries();
    test_selection_records();
    fclose(log_file);
    return 0;
}
