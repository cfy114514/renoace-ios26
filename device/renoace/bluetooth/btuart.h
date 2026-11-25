#pragma once
#include <stddef.h>
#include <stdint.h>

struct bt_uart {
    unsigned tx_depth, rx_depth, pending, started, dead;
    uint32_t word;
};

int bt_uart_open(struct bt_uart *uart);
int bt_uart_speed(struct bt_uart *uart, unsigned baud);
int bt_uart_flow(struct bt_uart *uart, int enabled);
int bt_uart_power_on(struct bt_uart *uart);
int bt_uart_write(struct bt_uart *uart, const uint8_t *data, size_t size, unsigned timeout_ms);
int bt_uart_getc(struct bt_uart *uart, uint8_t *byte, unsigned timeout_ms);
int bt_uart_close(struct bt_uart *uart);
