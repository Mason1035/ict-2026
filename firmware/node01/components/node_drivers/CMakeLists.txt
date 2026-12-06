idf_component_register(SRCS "sensors.cpp" "i2c_bus.cpp" "tft_st7735.cpp" INCLUDE_DIRS "include"
    REQUIRES node_board node_contracts esp_driver_i2c esp_driver_spi esp_driver_gpio esp_timer freertos)
