#include <stdio.h>
#include <sys/dispatch.h>
#include <sys/neutrino.h>

int main(void) {
    name_attach_t *attach = name_attach(NULL, "sensor_server", 0);
    if (attach == NULL) { perror("name_attach"); return 1; }
    for (;;) {
        struct _msg_info info;
        int rcvid = MsgReceive(attach->chid, &info, sizeof(info), NULL);
        if (rcvid == -1) { perror("MsgReceive"); break; }
        if (rcvid == 0) { continue; } /* pulse */
        MsgReply(rcvid, 0, NULL, 0);
    }
    return 0;
}
