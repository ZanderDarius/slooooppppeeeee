# Slope Pygame Port

This folder contains an editable Pygame implementation of Slope-style gameplay.

## Run

1. Create/activate a Python environment.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Start the game:
   ```bash
   python main.py
   ```

## Controls

- `A` / `D` or `Left` / `Right`: move
- `Space`: start/restart
- `Esc`: quit

## Note on parity

The original repository is a compiled Unity WebGL build (`.unityweb` files only), not editable Unity source. This port recreates the gameplay in Python/Pygame so you can edit and run locally.
