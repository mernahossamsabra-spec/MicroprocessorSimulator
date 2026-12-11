# Microprocessor Architecture Simulator (CSEN 702)

A cycle-by-cycle simulator with a GUI for two architectures:

- **Tomasulo**: reservation stations, load/store buffers, register renaming, a common data bus (CDB), a 2-bit branch predictor with flushing, and a data cache.
- **Regular pipeline**: 5 stages (IF, ID, EX, MEM, WB) with forwarding, pipelined FP units, and the same cache and branch predictor.

Only one architecture runs at a time. You choose it in the GUI.

## Requirements

- Python 3.10 or newer (tested with 3.13)
- The packages in `requirements.txt`: `PySide6_Essentials` for the GUI and `pytest` for the tests

## Install

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell refuses to run the activate script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and try again.

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python main.py
```

1. Choose **Tomasulo** or **Regular Pipeline** in the **Architecture** dropdown.
2. Type or paste a program into **Assembly Instructions**, or click **Open** to load a `.txt` / `.asm` file (try the files in `samples/`).
3. Optionally fill in **Initial Registers** (one per line, e.g. `R1=100`, `F2=5.0`) and **Initial Memory Overrides** (`address=value`, stored as an 8-byte double, e.g. `16=6.0`).
4. Set latencies, cache, and station/buffer sizes in the configuration boxes.
5. Click **Load Program**. Settings are read at this point, so click it again after changing any setting.
6. Click **Next Cycle** to step, **Previous** to go back, or **Run All** to finish. **Reset** goes back to cycle 0.

The left sidebar lists every section: click one to scroll there. Below it, **What changed in cycle N** lists everything the shown cycle changed (issues, CDB broadcasts, stations filled or freed, register and Qi updates, cache hits, misses and fills, memory writes, flushes, predictor updates). Click a change to jump to its row, which is selected and its section outlined. The list follows **Previous** and the cycle slider too.

**Click-to-trace:** click any row in Instruction Status (or the timeline / pipeline timing table) to trace that instruction. Every row it touches at the shown cycle is highlighted at once: its reservation station or buffer, the station it waits for (Qj/Qk), its destination and source registers, its address-calculation entry, its CDB entry, and the memory bytes, cache line and cache request it uses. The sidebar list becomes **Trace of I<n> at cycle N**; click an item to jump to it. The trace follows Next, Previous and the slider. Press **Clear trace** to go back to What changed.

Drag the bar between the section menu and the list to give either more room. **Hide sidebar** (top-left, or Ctrl+B) hides the whole sidebar so the tables use the full width; press **Show sidebar** to bring it back.

Each cycle shows the instruction queue, instruction status, reservation stations, load/store buffers, register file with Qi tags, cache lines, pending memory requests, main memory (hex, binary and decoded doubles), statistics, and an event log.

## Run the tests

```bash
python -m pytest -q tests
```

`tests/test_samples.py` runs every program in `samples/` exactly as written, on both architectures.

## Supported instructions

| Type | Instructions |
|---|---|
| Integer ALU | `ADDI`, `SUBI` (also `DADDI`, `DSUBI`, `DADD`, `DSUB`) |
| FP ALU | `ADD.D`, `SUB.D`, `MUL.D`, `DIV.D` |
| Loads | `LW` (4-byte int), `LD` (8 bytes), `L.S` (4-byte float), `L.D` (8-byte double) |
| Stores | `SW`, `SD`, `S.S`, `S.D` |
| Branches | `BEQ`, `BNE`, `BEQZ`, `BNEZ` |

Syntax follows the project description: `ADDI R1, R0, #8`, `L.D F0, 0(R1)`, `BNE R1, R2, LOOP`. A label can be on its own line (`LOOP:`) or in front of an instruction (`SKIP: ADDI R3, R0, #9`). A `#` before a number is an immediate. Comments start with `;`, `//`, or a `#` that is not an immediate.

## Sample programs (`samples/`)

| File | Shows |
|---|---|
| `01_spec_example.txt` | The project description's loop (set `F4=2.0`, `F6=1.0`) |
| `02_raw_war_waw.txt` | RAW, WAR and WAW hazards, renaming |
| `03_address_clash.txt` | A load waiting for a store to the same address |
| `04_branch_mispredict.txt` | Misprediction and flush |
| `05_word_and_single.txt` | `LW`/`SW` and `L.S`/`S.S` (4-byte values) |
| `06_cache_lru.txt` | Fully associative cache with no conflict misses |
| `07_store_forwarding.txt` | Pipeline store data forwarded into MEM |

The comment at the top of each file lists the registers to set and the expected results.

## Design decisions and assumptions

**Memory**
- Byte-addressable, default 1024 bytes. Doubles (`L.D`/`S.D`, and `LD`/`SD`) take 8 consecutive bytes in IEEE-754 format, big-endian (most significant byte at the lowest address). `LW`/`SW` use 4-byte signed integers and `L.S`/`S.S` 4-byte floats.
- Bytes 0-79 start as the doubles 4, 2, 3, 6, 5, 10, 7, 8, 9, 9. All other bytes start at 0.

**Cache**
- Data cache only, starting empty. Fully associative with LRU replacement. Lines = cache size / block size.
- Hit time = hit latency. Miss time = hit latency + miss penalty. An access that spans two blocks fills both for one penalty.
- Write hit: write-through. Write miss: write-allocate.
- At most two memory operations are in flight together. As the description allows, they are assumed to touch different blocks.

**Tomasulo**
- Issue: one instruction per cycle, in order. Loads and stores issue straight into a load/store buffer. Their address is computed in program order, then written into the buffer's A field.
- Execute: every station whose operands are ready executes. There is no limit per unit type.
- Write result: the CDB carries one result per cycle by default (configurable). When two results are ready together, the oldest instruction wins and the other waits a cycle.
- A station or buffer freed in cycle N can be reused from cycle N + 1.
- Address clashes: a load waits for any older store to overlapping bytes, and a store waits for older loads and stores to overlapping bytes. Only the clashing instruction waits; issue continues.
- Branches use the integer stations. One branch can be pending at a time. Instructions after it issue on the predicted path but do not execute until it resolves. On a misprediction they are flushed and the register status is restored.

**Branch prediction**
- 2-bit saturating counter, starting at 11 (strongly taken). The standard state diagram is used.

**Regular pipeline**
- Branches resolve in ID. Full forwarding is used.
- FP add, multiply and divide units are pipelined (stages A1.., M1.., D1..). The integer unit is not.
- A store needs only its base register to leave ID. The value it stores is forwarded into MEM.
- A load in MEM waits for an older store to the same bytes.

## Project structure

```
main.py            Start the GUI
core/              Instructions, parser, configuration, simulation controller
hardware/          Memory, cache, register file, branch predictor
tomasulo/          Tomasulo engine, stations, buffers, address unit, CDB
pipeline/          Regular pipeline, hazard detection, forwarding
gui/               PySide6 windows and views
samples/           Demo programs
tests/             pytest suite
```
