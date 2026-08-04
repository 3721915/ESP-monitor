#include "monitor_transport.h"

#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#include "cJSON.h"
#include "dashboard.h"
#include "driver/uart.h"
#include "esp_err.h"
#include "esp_log.h"
#include "soc/uart_channel.h"

#define MONITOR_UART UART_NUM_0
#define MONITOR_BAUD_RATE 115200
#define MONITOR_LINE_MAX 512

static const char *TAG = "monitor_transport";
static QueueHandle_t data_queue;

static uint8_t clamp_percent(double value)
{
    if(value < 0) {
        return 0;
    }
    if(value > 100) {
        return 100;
    }
    return (uint8_t)(value + 0.5);
}

static double json_number(const cJSON *root, const char *name, double fallback)
{
    const cJSON *item = cJSON_GetObjectItemCaseSensitive(root, name);
    return cJSON_IsNumber(item) ? item->valuedouble : fallback;
}

static void json_text(const cJSON *root, const char *name, char *output, size_t output_size)
{
    const cJSON *item = cJSON_GetObjectItemCaseSensitive(root, name);
    const char *value = cJSON_IsString(item) ? item->valuestring : "";
    snprintf(output, output_size, "%s", value);
}

static codex_status_t parse_status(const char *status)
{
    if(strcmp(status, "running") == 0) return CODEX_STATUS_RUNNING;
    if(strcmp(status, "waiting") == 0) return CODEX_STATUS_WAITING;
    if(strcmp(status, "success") == 0) return CODEX_STATUS_SUCCESS;
    if(strcmp(status, "error") == 0) return CODEX_STATUS_ERROR;
    if(strcmp(status, "offline") == 0) return CODEX_STATUS_OFFLINE;
    return CODEX_STATUS_IDLE;
}

static bool parse_packet(const char *line, dashboard_data_t *data)
{
    cJSON *root = cJSON_Parse(line);
    if(!cJSON_IsObject(root)) {
        cJSON_Delete(root);
        return false;
    }

    memset(data, 0, sizeof(*data));
    data->p_core = clamp_percent(json_number(root, "p", 0));
    data->e_core = clamp_percent(json_number(root, "e", 0));
    data->memory_gb = (float)json_number(root, "mem_gb", 0);
    data->swap_gb = (float)json_number(root, "swap_gb", 0);
    data->elapsed_seconds = (uint32_t)json_number(root, "elapsed", 0);

    char status[16];
    json_text(root, "status", status, sizeof(status));
    data->codex_status = parse_status(status);
    json_text(root, "task", data->task, sizeof(data->task));
    json_text(root, "stage", data->stage, sizeof(data->stage));

    cJSON_Delete(root);
    return true;
}

static void monitor_uart_task(void *argument)
{
    (void)argument;
    char line[MONITOR_LINE_MAX];
    size_t line_length = 0;
    uint8_t input[64];
    bool first_packet_received = false;

    while(true) {
        int length = uart_read_bytes(MONITOR_UART, input, sizeof(input), pdMS_TO_TICKS(100));
        if(length < 0) {
            ESP_LOGE(TAG, "UART read failed");
            vTaskDelay(pdMS_TO_TICKS(500));
            continue;
        }
        for(int i = 0; i < length; ++i) {
            uint8_t byte = input[i];
            if(byte == '\n') {
                line[line_length] = '\0';
                dashboard_data_t data;
                if(line_length > 0 && parse_packet(line, &data)) {
                    xQueueOverwrite(data_queue, &data);
                    if(!first_packet_received) {
                        ESP_LOGI(TAG, "First dashboard packet received");
                        first_packet_received = true;
                    }
                }
                line_length = 0;
            } else if(byte != '\r') {
                if(line_length < sizeof(line) - 1) {
                    line[line_length++] = (char)byte;
                } else {
                    line_length = 0;
                }
            }
        }
    }
}

QueueHandle_t monitor_transport_start(void)
{
    data_queue = xQueueCreate(1, sizeof(dashboard_data_t));
    if(data_queue == NULL) {
        ESP_LOGE(TAG, "Unable to create monitor queue");
        return NULL;
    }

    uart_config_t uart_config = {
        .baud_rate = MONITOR_BAUD_RATE,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };
    ESP_ERROR_CHECK(uart_param_config(MONITOR_UART, &uart_config));
    ESP_ERROR_CHECK(uart_set_pin(MONITOR_UART,
                                 UART_NUM_0_TXD_DIRECT_GPIO_NUM,
                                 UART_NUM_0_RXD_DIRECT_GPIO_NUM,
                                 UART_PIN_NO_CHANGE,
                                 UART_PIN_NO_CHANGE));

    if(!uart_is_driver_installed(MONITOR_UART)) {
        esp_err_t result = uart_driver_install(MONITOR_UART, 2048, 0, 0, NULL, 0);
        if(result != ESP_OK) {
            ESP_LOGE(TAG, "Unable to install UART driver: %s", esp_err_to_name(result));
            return data_queue;
        }
    } else {
        ESP_LOGI(TAG, "Reusing the existing UART0 driver");
    }
    ESP_ERROR_CHECK(uart_flush_input(MONITOR_UART));

    if(xTaskCreate(monitor_uart_task, "monitor_uart", 4096, NULL, 5, NULL) != pdPASS) {
        ESP_LOGE(TAG, "Unable to create UART monitor task");
    } else {
        ESP_LOGI(TAG, "Listening on UART0 RX GPIO%d at %d baud",
                 UART_NUM_0_RXD_DIRECT_GPIO_NUM, MONITOR_BAUD_RATE);
    }
    return data_queue;
}
