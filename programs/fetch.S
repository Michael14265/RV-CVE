# Reference assembly for fetch.hex; padding to 512 words is RV32I NOP.
# Fetch only reads this program; execution/branch decisions are external.
    addi x1, x0, 5
    addi x2, x0, 7
    add  x3, x1, x2
    sub  x4, x2, x1
    slli x5, x1, 2
    srli x6, x2, 1
    and  x7, x1, x2
    or   x8, x1, x2
    xor  x9, x1, x2
    slt  x10, x1, x2
    addi x11, x0, 3
loop:
    addi x11, x11, -1
    bne  x11, x0, loop
stop:
    jal  x0, stop
