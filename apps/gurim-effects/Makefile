.DEFAULT_GOAL := all

libgurim.so: dinamica.c loudness.inc deep_vigia.inc deep_voz.inc gate_voz.inc zumbido.inc chiado.inc
	$(CC) -O3 -Wall -Wextra -fPIC -shared -o $@ $< -lm -ldl -lpthread

gurim-pipewire: gurim-pipewire.c df_sono.c
	$(CC) -O2 -Wall -Wextra -rdynamic -o $@ $^ -ldl $$(pkg-config --cflags --libs libpipewire-0.3)

.PHONY: all
all: libgurim.so gurim-pipewire
