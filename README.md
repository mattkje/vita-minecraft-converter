# vita-minecraft-converter

Converts a **Minecraft: PlayStation Vita Edition** world (Legacy Console Edition, up to the
Update Aquatic era) into a **Java Edition** world for any current Java version.

It keeps the terrain (both chunk formats the Vita uses), chests and other block entities, mobs,
villagers and their trades, the player (inventory, XP, position), aquatic blocks (kelp, seagrass,
coral, bubble columns), stripped logs and the newer wood blocks.

## How it works

1. **`tools/unpack_vita.py`**: unpacks the decrypted `GAMEDATA.bin` container into its files
   (region files, `level.dat`, players, structure data).
2. **`tools/to_java.py`**: writes a Java world in the 1.11 format (DataVersion 922), which is
   what the console's NBT already looks like. Blocks 1.11 can't express are written as placeholders and
   listed in `patches.json`.
3. **`tools/upgrade.sh`**: runs the vanilla server once with `--forceUpgrade`, so Mojang's own
   DataFixers upgrade blocks, items, entities and `level.dat` to the server's version.
4. **`tools/apply_patches.py`**: puts the console-only blocks back into the upgraded chunks.

`convert.sh` runs all four. `tools/make_player.py` gives a Java account the console player on a
dedicated server (servers ignore the singleplayer player in `level.dat`).

## Usage

Requirements: Python 3.10+, Java (the version your `server.jar` needs) and the
[vanilla server jar](https://www.minecraft.net/download/server) for the Java version you want.

```sh
./convert.sh GAMEDATA.bin server.jar "My World" --name "My World" --accept-eula
# on a server, give your Java account the console player:
python3 tools/make_player.py "My World.java11" "My World" <your-account-uuid>
```

Options for `to_java.py` (also accepted by `convert.sh`):

- `--name`: the world's name.
- `--player NAME`: which console player to bring over. By default it's the first named one.
- `--no-border`: skip the world border. Without it, a border is placed at the console world's
  edge (864×864 for a classic world). You can remove it later in game with
  `/worldborder set 59999968`.

`--accept-eula` is required because the upgrade step runs the vanilla server
([Minecraft EULA](https://aka.ms/MinecraftEULA)).

## Getting the save off the Vita

Vita savedata is PFS-encrypted. Copying `ux0:user/00/savedata/PCSB00560/...` over FTP gives
encrypted files. On a hacked Vita, use VitaShell:

1. Open `ux0:user/00/savedata/` and highlight the game's folder (PCSB00560 EU, PCSE00491 US).
2. Press △ → **Open decrypted**.
3. Copy the world's folder (`<TITLEID>-<yymmddhhmmss>`) to `ux0:data/`.
4. Copy its `GAMEDATA.bin` off the Vita.

## Format notes

All of these were checked against real saves.

**Container (`GAMEDATA.bin`)**

- Starts with `u32 0`, then `u32 uncompressed size` (little-endian).
- The rest is "Vita RLE": byte `0x00 n` means *n* zero bytes, and any other byte is copied as is.
- Inside: `u32 file-table offset`, `u32 file count`, `u16 original save version`, `u16 save version`.
  Each file-table entry is 144 bytes: a UTF-16LE name (128 bytes), then `u32 length`, `u32 offset`
  and `u64 time`.

**Region files**

- McRegion layout, but the header is little-endian.
- Each chunk starts with `u32 flags|compressed size` (bit 31 = RLE) and `u32 size`.
- The payload is zlib-compressed. If the RLE flag is set, it also needs 4J's RLE: `0xFF n` gives
  *n+1* × `0xFF` when n < 3, or *n+1* × the next byte otherwise.

**Chunk v12 (aquatic)**

- Header (big-endian): version, x, z, last update, inhabited time.
- Block data: 16 sections, each of 64 grids of 4×4×4 blocks. A section starts with 64 little-endian
  `u16` grid indices: format in bits 12–15, palette offset in bits 0–11 × 4, counted from after the
  0x80-byte index table.
- Grid formats:
  - **0:** a single block.
  - **2/4/6/8:** a palette at 1, 2, 3 or 4 bits per block (bit-planes).
  - **Odd formats** (3, 5, 7, 9) add a second "liquid" layer.
  - **E/F:** raw values.
- Block value = `((b1 << 4) | (b0 >> 4)) & 0x1FF` (9 bits), data = `b0 & 0xF`. Bit `0x800` means waterlogged.
- After the blocks come 4 sparse light arrays, a 256-byte heightmap, a `u16` populated flag,
  256 bytes of biomes, then NBT.

**Chunk v8 (older)**

- 4J's `CompressedTileStorage` for blocks (lower and upper 128 blocks), then `SparseDataStorage` for
  data, then light.
- Chunks that weren't re-saved after the Aquatic update stay in this format.

**Console-only block IDs**

| ID | Block |
|---|---|
| 256 | conduit |
| 258 | kelp (stacked, age in data; the Minecraft Wiki lists 258 as "coral block", but saves disagree) |
| 263 | coral |
| 264 | coral fan |
| 265 | dead coral fan |
| 269 | dried kelp block |
| 270 | seagrass (data 1 = upper half, 2 = lower half) |
| 271 | sea pickle |
| 272 | bubble column |
| 273 | blue ice |
| 274–278 | wood trapdoors |
| 279 | turtle egg |
| 291–293 | prismarine stairs |
| 295–300 | stripped logs |
| 301–305 | pressure plates |
| 306–310 | buttons |
| 311/312 | prismarine slabs |
| 313–318 | wood (bark) |

**Known limits**

- Chunks the console never saved are generated fresh by Java, so there are seams at the edges of
  the old world.
- Block light is recalculated by the game.
- A few rarely seen console IDs (for example 257) aren't known; they become air, and the
  conversion log says so.

## Credits

- Legacy Console format notes from [Minecraft Legacy Docs](https://modifiedcommand.github.io/Legacy-Docs/Saves).
- Java 1.12 ID tables from [PrismarineJS/minecraft-data](https://github.com/PrismarineJS/minecraft-data)
  (MIT), downloaded by `tools/fetch_tables.sh`.
