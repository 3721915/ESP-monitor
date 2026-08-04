#ifndef MONITOR_TRANSPORT_H
#define MONITOR_TRANSPORT_H

#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"

QueueHandle_t monitor_transport_start(void);

#endif
