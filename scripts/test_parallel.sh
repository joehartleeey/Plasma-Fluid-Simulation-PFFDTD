cd /workspace/github__joehartleeey__Plasma-Fluid-Simulation-PFFDTD
BB_CPU=local make serial
BB_CPU=local make parallel          # binary: build/pffdtd_parallel_local

mkdir -p /tmp/ptest
# args: <str> <out> <fp Hz> <f_col> <f_cyc> <angE> <angA> <T>
time ./build/pffdtd_serial_local  inputs/dipoleTest /tmp/ptest/ser 1e6 0.2 0 90 0 0
time OMP_NUM_THREADS=1  ./build/pffdtd_parallel_local inputs/dipoleTest /tmp/ptest/p1 1e6 0.2 0 90 0 0
time OMP_NUM_THREADS=8  ./build/pffdtd_parallel_local inputs/dipoleTest /tmp/ptest/p8 1e6 0.2 0 90 0 0