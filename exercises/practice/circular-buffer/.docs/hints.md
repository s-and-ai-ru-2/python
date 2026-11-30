# Hints

## General

- A circular buffer is a fixed-size data structure that uses a single, fixed-size memory buffer connected end-to-end.
- It operates on a FIFO (First-In, First-Out) basis, maintaining read and write positions that wrap around when they reach the end of the allocated buffer.

## Python-Specific Guidance

### Exception Contract: Subclassing `BufferError`

In Python, custom exceptions are defined as classes inheriting from standard exception types. This exercise requires two custom exception classes: `BufferFullException` and `BufferEmptyException`.

The exercise specification explicitly requires these exceptions to inherit from Python's built-in [`BufferError`][BufferError-doc] (which itself inherits from `StandardError` / `Exception`).

```python
class BufferFullException(BufferError):
    """Exception raised when CircularBuffer is full."""
    def __init__(self, message):
        self.message = message
```

#### Micro-Example (Correct Contract)
When `BufferFullException` correctly subclasses `BufferError`:
```python
class BufferFullException(BufferError):
    def __init__(self, message):
        self.message = message

err = BufferFullException("Circular buffer is full")
isinstance(err, BufferError)  # Returns: True
err.args[0]                   # Returns: 'Circular buffer is full'
```

#### Contrasting Input / Common Pitfall (Incorrect Inheritance)
A frequent mistake is subclassing the general `Exception` class instead of `BufferError`:
```python
class BufferFullException(Exception):
    def __init__(self, message):
        self.message = message

err = BufferFullException("Circular buffer is full")
isinstance(err, BufferError)  # Returns: False
```

#### Why Outcomes Differ
The test suite validates exception handling using:
```python
with self.assertRaises(BufferError) as err:
    buf.write("2")
```
In Python's class hierarchy, an instance of `Exception` is not an instance of `BufferError`. If `BufferFullException` inherits directly from `Exception`, `assertRaises(BufferError)` will not catch the raised error, resulting in an uncaught exception failure. Furthermore, passing the error string to `super().__init__(message)` or setting `self.message = message` ensures `err.args[0]` contains the expected description.

For more details on exception hierarchies and custom exceptions, see:
- [Python Standard Library: Built-in Exceptions — BufferError][BufferError-doc]
- [Python Tutorial: User-defined Exceptions][user-defined-exceptions-doc]

### Data Structure Options & Capacity Semantics

There are two common idioms for implementing circular buffer semantics in Python:

1. **Fixed-Length Sequence with Modulo Pointers (Reference Approach):**
   - Underpinned by a fixed-length `bytearray(capacity)` or a pre-allocated `list`.
   - Track `read_point` and `write_point` indices, advancing them using modulo arithmetic: `(point + 1) % capacity`.
   - Overwrite logic explicitly advances the `read_point` when full to overwrite the oldest element.

2. **Double-Ended Queue (`collections.deque`):**
   - Python's standard [`collections.deque`][deque-doc] supports a `maxlen` argument: `collections.deque(maxlen=capacity)`.
   - **Important Pitfall:** When a `deque` with `maxlen` reaches full capacity, `deque.append()` silently discards the element at the opposing end without raising an error. Because `CircularBuffer.write()` must raise `BufferFullException` on full capacity (rather than silently overwriting), you must check `len(self.buffer) == self.capacity` before appending in `write()`. `overwrite()`, conversely, matches `deque.append()`'s natural behavior.

[BufferError-doc]: https://docs.python.org/3/library/exceptions.html#BufferError
[user-defined-exceptions-doc]: https://docs.python.org/3/tutorial/errors.html#user-defined-exceptions
[deque-doc]: https://docs.python.org/3/library/collections.html#collections.deque
