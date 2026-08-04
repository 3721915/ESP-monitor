#ifndef DASHBOARD_H
#define DASHBOARD_H

#include <stdint.h>

#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"

typedef enum {
    CODEX_STATUS_IDLE = 0,
    CODEX_STATUS_RUNNING,
    CODEX_STATUS_WAITING,
    CODEX_STATUS_SUCCESS,
    CODEX_STATUS_ERROR,
    CODEX_STATUS_OFFLINE,
} codex_status_t;

typedef struct {
    uint8_t p_core;
    uint8_t e_core;
    float memory_gb;
    float swap_gb;
    codex_status_t codex_status;
    uint32_t elapsed_seconds;
    char task[128];
    char stage[48];
} dashboard_data_t;

void dashboard_create(QueueHandle_t data_queue);

#endif
