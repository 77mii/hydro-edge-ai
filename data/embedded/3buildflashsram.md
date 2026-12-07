

### Three-Build Flash & SRAM Footprint Verification (Manuscript Table 5)
Compiled on **PlatformIO Core 6.2.0 / Espressif32 8.0.0** (`framework-arduinoespressif32 @ 3.3.12`, `xtensa-esp32-elf-g++ 14.2.0`, `-Os -Wall -Wextra -Werror`) targeting `esp32dev` (`1,310,720` B app Flash partition, `327,680` B static DRAM):

| Build Configuration | `ENABLE_CLIMATE_AI` | `ENABLE_NUTRIENT_AI` | Linked Flash (Bytes) | Flash (%) | Static SRAM (Bytes) | SRAM (%) | `tinyml_runner.cpp.o` (`.text` / `.bss`) |
| :--- | :---: | :---: | ---: | ---: | ---: | ---: | ---: |
| **1. Full Dual-AI Firmware** | `1` | `1` | `1,203,933` | `91.85%` (`91.9%`) | `50,868` | `15.52%` (`15.5%`) | `1,321 B` / `2 B` |
| **2. Climate AI Disabled** | `0` | `1` | `1,203,717` | `91.84%` (`91.8%`) | `50,860` | `15.52%` (`15.5%`) | `1,081 B` / `1 B` |
| **3. Nutrient AI Disabled** | `1` | `0` | `1,203,625` | `91.83%` (`91.8%`) | `50,860` | `15.52%` (`15.5%`) | `1,003 B` / `1 B` |
| **Baseline (Both AI Disabled)** | `0` | `0` | `1,203,373` | `91.81%` (`91.8%`) | `50,860` | `15.52%` (`15.5%`) | `761 B` / `0 B` |
| *Boot Benchmark Build (`BENCH=1`)* | `1` | `1` | `1,208,273` | `92.18%` (`92.2%`) | `52,068` | `15.89%` (`15.9%`) | `4,629 B` / `2 B` (+`1,200 B` `.data`) |

#### Isolated Per-Model Footprint Deltas
| Edge-AI Model | Linked Flash Delta (`ΔFlash`) | Share of 1.25 MB App Partition | Object `.text` Delta | Static `.bss` Instance Size | Linked `.dram0.bss` Delta (8-B Aligned) | Dynamic Heap |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **`ClimateTree`** (*Build 1 − Build 2*) | **`+216` B** | `+0.0165%` | `+240` B | **`1` B** (`0` B `.data`) | `+8` B | `0` B |
| **`NutrientTree`** (*Build 1 − Build 3*) | **`+308` B** | `+0.0235%` | `+318` B | **`1` B** (`0` B `.data`) | `+8` B | `0` B |
| **Combined Dual-Tree** (*Build 1 − Baseline*) | **`+560` B** *(incl. `36` B shared soft-float helper)* | `+0.0427%` | `+560` B | **`2` B** (`0` B `.data`) | `+8` B | `0` B |
