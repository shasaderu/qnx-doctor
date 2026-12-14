NAME=old_app
SRCS=main.cc missing_driver.c
LIBS+=-lm libsocket.so
CCFLAGS+=-Wall
CC=/opt/qnx710/host/linux/x86_64/usr/bin/qcc
NAM=typo_here
