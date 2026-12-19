.DEFAULT_GOAL := all

libgurim.so: dinamica.c loudness.inc deep_vigia.inc deep_adaptativo.inc gate_voz.inc
	$(CC) -O3 -Wall -Wextra -fPIC -shared -o $@ $< -lm -ldl -lpthread

gurim-pipewire: gurim-pipewire.c
	$(CC) -O2 -Wall -Wextra -o $@ $< $$(pkg-config --cflags --libs libpipewire-0.3)

.PHONY: all
all: libgurim.so gurim-pipewire
