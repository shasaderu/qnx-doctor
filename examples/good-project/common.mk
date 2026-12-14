ifndef QCONFIG
QCONFIG=qconfig.mk
endif
include $(QCONFIG)

NAME=sensor_server
SRCS=main.c sensor.c
LIBS+=m
CCFLAGS+=-Wall -O2
CXXFLAGS+=-Wall -O2
INSTALLDIR=usr/bin

include $(MKFILES_ROOT)/qtargets.mk
