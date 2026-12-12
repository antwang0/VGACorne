# VGACorne (f446 module)

VGACorne is a hall-effect split Corne (3×6 + 3) whose MCU sits on a
swappable module on the right half. The left half's analog muxes are read over a VGA cable.
This keyboard is for the **STM32F446RET6 (USB full speed, 1 kHz)** module.

- **Hardware:** [VGACorne](../../../../README.md)
- **Bootloader:** factory DFU bootloader. To enter it:
  - hold **BOOT** (reachable through the case floor) while plugging in the keyboard,
  - press `SP_BOOT` (adjust layer: hold both layer keys, or raise and the key
    beside it, which works with the right half alone; then the top-left or
    bottom-right key), or
  - use the web configurator.
- Needs [`detachable.patch`](../../detachable.patch): the VGA cable can be
  plugged and unplugged with the keyboard running. After plugging it in, the
  left half calibrates once its keys have been still for half a second.
