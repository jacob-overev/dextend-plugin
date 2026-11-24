/* Dextend | Developed by Overev. Feed test HCI datagrams to the ordinary bridge loop. */
#define main bridge_main
#include "../../src/native/probe.c"
#undef main

int main(int argc, char **argv)
{
    struct sockaddr_un address = {.sun_family = AF_UNIX};
    const char *path = getenv("TEST_RADIO_SOCKET");
    if (!path || strlen(path) >= sizeof address.sun_path)
        return 2;
    strcpy(address.sun_path, path);
    pairing_fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    if (pairing_fd < 0 || bind(pairing_fd, (struct sockaddr *)&address, sizeof address))
        return 2;
    return bridge_main(argc, argv);
}
