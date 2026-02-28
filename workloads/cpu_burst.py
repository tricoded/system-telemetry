import time, math

DUR_S = 20
t0 = time.time()
x = 0.0
while time.time() - t0 < DUR_S:
    x += math.sqrt(12345.6789)

print("cpu_burst_done", x)