def slices(series, length):
    if not series:
        raise ValueError('series cannot be empty')
    elif length == 0:
        raise ValueError('slice length cannot be zero')
    elif length < 0:
        raise ValueError('slice length cannot be negative')
    elif len(series) < length:
        raise ValueError('slice length cannot be greater than series length')

    # A series of length N has (N - length + 1) contiguous slices; each starts at 0 <= start <= N - length.
    slice_count = len(series) - length + 1
    return [series[start:start + length] for start in range(slice_count)]
