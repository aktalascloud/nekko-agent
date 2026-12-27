#include <cstdint>
#include <cstring>
#include <algorithm>
#include <thread>
#include <cmath>
#include <atomic>
#include <immintrin.h>
#include "ggml.h"

// Each independent batch contains a single type and one shared vector of
// per-column weights. The full solve and ordering live in quant_bf16.py.
extern "C" __declspec(dllexport) int pack_rows(
    int q, int n, int k, int threads,
    const float * input, uint8_t * out, float * decoded, const float * importance,
    float refine) {
    if (n < 1 || k < 256 || k%256 || threads < 1 || threads > 5) return 0;
    if (q!=8 && q!=10 && q!=11 && q!=14 && q!=16 && q!=17 && q!=18 && q!=21 && q!=22 && q!=42) return 0;
    const ggml_type type=ggml_type(q);
    ggml_quantize_init(type);
    const auto * tt=ggml_get_type_traits(type);
    if (!tt || !tt->to_float) return 0;
    const size_t stride=ggml_row_size(type,k), sub=ggml_row_size(type,256);
    std::atomic<bool> ok(true);
    auto worker=[&](int id) {
        int a=n*id/threads, b=n*(id+1)/threads;
        if (a>=b) return;
        if (ggml_quantize_chunk(type,input+size_t(a)*k,out+size_t(a)*stride,0,b-a,k,importance)!=(b-a)*stride) {
            ok.store(false);
            return;
        }
        for (int i=a;i<b;i++) {
            uint8_t * bytes=out+size_t(i)*stride;
            float * row=decoded+size_t(i)*k;
            tt->to_float(bytes,row,k);
            if (refine<=0 || q==8 || q==10 || q==42) continue;
            // For fixed codes, the weighted least-squares multiplier is <w,r>/<r,r>.
            // Recompute using actual decoded half scales and clamp to avoid scale spikes.
            for (int j=0;j<k;j+=256) {
                const float* w=input+size_t(i)*k+j;
                __m256 wx=_mm256_setzero_ps(), xx=_mm256_setzero_ps();
                for(int z=0;z<256;z+=8){
                    __m256 r=_mm256_loadu_ps(row+j+z);
                    __m256 t=_mm256_mul_ps(r,_mm256_loadu_ps(importance+j+z));
                    wx=_mm256_fmadd_ps(t,_mm256_loadu_ps(w+z),wx);
                    xx=_mm256_fmadd_ps(t,r,xx);
                }
                alignas(32) float numer[8],denom[8];
                _mm256_store_ps(numer,wx); _mm256_store_ps(denom,xx);
                double f=0,g=0;
                for (int z=0;z<8;z++) { f+=numer[z]; g+=denom[z]; }
                if (!(g>1e-25 && f>0)) continue;
                const float scale=1.0f+refine*std::clamp(float(f/g)-1.f,-0.125f,0.125f);
                auto * p=bytes+size_t(j/256)*sub+((q==11 || q==14) ? sub-2 : 0);
                uint16_t half;
                std::memcpy(&half,p,2);
                const auto old=_cvtsh_ss(half);
                half=_cvtss_sh(old*scale,_MM_FROUND_TO_NEAREST_INT|_MM_FROUND_NO_EXC);
                if (std::isfinite(_cvtsh_ss(half))) std::memcpy(p,&half,2);
            }
            tt->to_float(bytes,row,k);
        }
    };
    std::thread helpers[4];
    for (int i=1;i<threads;i++) helpers[i-1]=std::thread(worker,i);
    worker(0);
    for (int i=1;i<threads;i++) helpers[i-1].join();
    return ok.load()?int(stride):0;
}

#include "glimmer_host_dequant.hpp"
// Independent readback using the runtime's own decoder rather than GGML.
extern "C" __declspec(dllexport) int atomic_decode(
    int q, int n, int k, int stride, const uint8_t * bytes, float * dest) {
    if (n<=0 || k<=0 || stride<=0) return 0;
    for(int i=0;i<n;i++){
        if (!strata::glimmer::dequant_row(q,bytes+size_t(i)*stride,dest+size_t(i)*k,k)) return 0;
    }
    return 1;
}
