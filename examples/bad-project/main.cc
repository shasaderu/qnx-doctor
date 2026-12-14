#include <sys/neutrino.h>
#include <hw/inout.h>

static const struct sigevent *isr(void *area, int id) { return NULL; }

int main(void) {
    int chid = ChannelCreate(0);
    int coid = ConnectAttach(0, 0, chid, 0, 0);
    MsgSend(coid, NULL, 0, NULL, 4);
    InterruptAttach(42, isr, NULL, 0, 0);
    name_attach(NULL, "old_app", 0);
    return 0;
}
