from string import ascii_lowercase
from time import time
import random
from itertools import cycle


class Cipher:

    def __init__(self, key=None):
        if key is None:
            random.seed(time())
            key = ''.join(random.choice(ascii_lowercase) for _ in range(100))
        self.key = key

    def _shift_char(self, character, key_char, direction):
        base = ord('a')
        char_offset = ord(character) - base
        key_offset = ord(key_char) - base
        shifted = (char_offset + direction * key_offset) % 26
        return chr(base + shifted)

    def encode(self, text):
        return ''.join(
            self._shift_char(character, key_char, direction=1)
            for character, key_char in zip(text, cycle(self.key))
        )

    def decode(self, text):
        return ''.join(
            self._shift_char(character, key_char, direction=-1)
            for character, key_char in zip(text, cycle(self.key))
        )