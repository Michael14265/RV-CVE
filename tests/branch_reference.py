"""ISA comparison model, independent of the RTL's shared comparator structure."""
def taken(kind, a, b, enable=True):
    if not enable:
        return 0
    sa = a if a < 0x80000000 else a - (1 << 32)
    sb = b if b < 0x80000000 else b - (1 << 32)
    return int({1: a == b, 2: a != b, 4: sa < sb, 8: sa >= sb,
                16: a < b, 32: a >= b}.get(kind, False))
