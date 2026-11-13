"""Write the example roof as a model file: python tests/write_example_model.py <path> [bays]"""
from pathlib import Path
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

from example_roof import example_roof
from solver import save

if __name__ == "__main__":
    save(example_roof(int(sys.argv[2]) if len(sys.argv) > 2 else 8), sys.argv[1])
