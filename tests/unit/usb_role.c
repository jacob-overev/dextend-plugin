/* Dextend | Developed by Overev. Simulate the phone-side USB controller. */
#define main role_program
#define open fixture_open
#define write fixture_write
#define ioctl fixture_ioctl
#define close fixture_close
#include "../../src/native/iphone-usb-role.c"
#undef main
#undef open
#undef write
#undef ioctl
#undef close
#include <assert.h>
#include <stdarg.h>

enum failure { HEALTHY, USB_OPEN, SUPPORT_ERROR, EMPTY_REPLY, UNSUPPORTED,
               CONTROL_OPEN, SHORT_WRITE, SWITCH_ERROR };

static enum failure fault;
static unsigned opens, closes, queries, switches, writes;
static int usb_open, control_open;

int fixture_open(const char *path, int flags, ...)
{
    opens++;
    if (!strcmp(path, "fixture-usb")) {
        assert(flags == O_RDWR);
        if (fault == USB_OPEN) return -1;
        usb_open = 1;
        return 10;
    }
    assert(!strcmp(path, "/sys/bus/platform/devices/ci_hdrc.0/inputs/a_suspend_req_inf"));
    assert(usb_open && queries == 1 && flags == O_WRONLY);
    if (fault == CONTROL_OPEN) return -1;
    control_open = 1;
    return 11;
}

int fixture_close(int fd)
{
    closes++;
    if (fd == 10) {
        assert(usb_open && !control_open);
        usb_open = 0;
    } else {
        assert(fd == 11 && control_open);
        control_open = 0;
    }
    return 0;
}

ssize_t fixture_write(int fd, const void *data, size_t size)
{
    assert(fd == 11 && control_open && size == 2 && !memcmp(data, "1\n", 2));
    writes++;
    return fault == SHORT_WRITE ? 1 : 2;
}

int fixture_ioctl(int fd, unsigned long request, ...)
{
    va_list args;
    va_start(args, request);
    struct usbdevfs_ctrltransfer *c = va_arg(args, struct usbdevfs_ctrltransfer *);
    va_end(args);
    assert(fd == 10 && usb_open && request == USBDEVFS_CONTROL);
    assert(c->timeout == 2000 && c->wIndex == 0);
    if (!queries) {
        queries++;
        assert(c->bRequestType == 0xc0 && c->bRequest == 0x53 && c->wValue == 0);
        assert(c->wLength == 4 && c->data);
        ((unsigned char *)c->data)[0] = fault == UNSUPPORTED ? 0 : 1;
        if (fault == SUPPORT_ERROR) return -1;
        return fault == EMPTY_REPLY ? 0 : 4;
    }
    assert(!control_open && writes == 1);
    switches++;
    assert(c->bRequestType == 0x40 && c->bRequest == 0x51 && c->wValue == 1);
    assert(!c->data && c->wLength == 0);
    return fault == SWITCH_ERROR ? -1 : 0;
}

int main(void)
{
    char *args[] = {"role", "fixture-usb", "--switch", NULL};
    assert(role_program(1, args) == 2 && !opens);
    assert(role_program(4, args) == 2 && !opens);
    args[2] = "--other";
    assert(role_program(3, args) == 2 && !opens);
    args[2] = "--switch";
    for (unsigned switching = 0; switching <= 1; switching++) {
        for (fault = HEALTHY; fault <= SWITCH_ERROR; fault++) {
            queries = switches = opens = writes = closes = 0;
            int supported = fault == HEALTHY || fault >= CONTROL_OPEN;
            int expected_success = supported && (!switching || fault == HEALTHY);
            assert(role_program(2 + switching, args) == !expected_success);
            assert(queries == (fault != USB_OPEN));
            assert(opens == 1U + (switching && supported));
            assert(writes == (switching && supported && fault != CONTROL_OPEN));
            assert(switches == (switching && (fault == HEALTHY || fault == SWITCH_ERROR)));
            assert(closes == (unsigned)(fault != USB_OPEN) + writes);
            assert(!usb_open && !control_open);
        }
    }
    return 0;
}
