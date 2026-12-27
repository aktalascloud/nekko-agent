// Compare one complete tile and a one-token tail to GGML on real packed weights.
// The input is a private sample of 128 blocks per type. Never export the sample.
#include "hip/glimmer_rdna2_i8.cuh"
#include "ggml.h"
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <stdexcept>
#include <vector>
using namespace strata::glimmer::rdna2::prompt;

static void check(hipError_t status) {
    if (status != hipSuccess) throw std::runtime_error(hipGetErrorString(status));
}
int main(int argc, char** argv) {
    if (argc != 2) return 2;
    std::ifstream f(argv[1], std::ios::binary);
    f.exceptions(std::ios::failbit | std::ios::badbit);
    constexpr int K = 256, N = 128, T = 129;
    std::vector<Q81Block> a(T * K / 32);
    std::vector<float> out(N * T);
    uint32_t seed = 41;
    for (auto& b : a) {
        b.ds = __floats2half2_rn(0.125f, 0.0f);
        for (auto& x : b.qs) {
            seed = seed * 1664525u + 1013904223u;
            x = int(seed >> 24) - 128;
        }
    }
    void *dx, *dw;
    float *dy;
    check(hipMalloc(&dx, a.size()*sizeof(a[0])));
    check(hipMalloc(&dw, N * 272));
    check(hipMalloc(&dy, out.size()*sizeof(float)));
    check(hipMemcpy(dx, a.data(), a.size()*sizeof(a[0]), hipMemcpyHostToDevice));
    int failures = 0;
    for (int q : {8, 10, 14, 19, 29, 42}) {
        const int bs = q == 42 ? 72 : q == 8 ? 272 : q == 10 ? 84 : q == 14 ? 210 : q == 19 ? 50 : 56;
        std::vector<uint8_t> packed(N * bs);
        f.read(reinterpret_cast<char*>(packed.data()), packed.size());
        std::vector<float> weights(N*K);
        if (q == 42) {
            for (int j=0; j<N*K; ++j) {
                auto p = &packed[j/64 * 18];
                ggml_fp16_t d;
                std::memcpy(&d, p, 2);
                weights[j] = ggml_fp16_to_fp32(d) * (int((p[2+j%64/4] >> (2*(j%4))) & 3) - 1);
            }
        } else {
            const auto* type = ggml_get_type_traits(static_cast<ggml_type>(q));
            if (!type || !type->to_float) return 3;
            type->to_float(packed.data(), weights.data(), N*K);
        }
        check(hipMemcpy(dw, packed.data(), packed.size(), hipMemcpyHostToDevice));
        check(hipMemset(dy, 0xff, out.size()*sizeof(float)));
        launch(q, dw, dx, dy, K, N, T, nullptr);
        check(hipGetLastError());
        check(hipMemcpy(out.data(), dy, out.size()*sizeof(float), hipMemcpyDeviceToHost));
        double maxErr = 0;
        int bad = 0;
        for (int t=0; t<T; ++t) for (int n=0; n<N; ++n) {
            double sum=0, absolute=0;
            for (int k=0; k<K; ++k) {
                const double v = weights[n*K+k] * 0.125 * a[(t*K+k)/32].qs[k%32];
                sum += v;
                absolute += std::abs(v);
            }
            const double err = std::abs(out[t*N+n]-sum)/std::max(absolute, 1e-14);
            maxErr=std::max(maxErr,err);
            if (!(err < 0.00001)) ++bad;
        }
        std::printf("q=%d pairs=%d failed=%d max_normalized_error=%.3g\n",q,N*T,bad,maxErr);
        failures+=bad;
    }
    check(hipFree(dy));
    check(hipFree(dw));
    check(hipFree(dx));
    return failures ? 1 : 0;
}
