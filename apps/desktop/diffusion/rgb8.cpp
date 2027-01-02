// Convert finite planar RGB tensors to packed RGB8 without a full float copy.
// Inputs may be channel slices of a larger frame or interleaved in time.
#include <immintrin.h>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace {
inline void store4(uint8_t* out, __m128i bytes) {
    _mm_storel_epi64(reinterpret_cast<__m128i*>(out), bytes);
    const auto tail = _mm_extract_epi32(bytes, 2);
    std::memcpy(out + 8, &tail, sizeof(tail));
}
template<bool Video>
inline __m256i convert(const float* p) {
    auto f = _mm256_loadu_ps(p);
    if constexpr (Video) f = _mm256_add_ps(f, _mm256_set1_ps(1.f));
    f = _mm256_mul_ps(f, _mm256_set1_ps(Video ? 127.5f : 255.f));
    f = _mm256_min_ps(_mm256_max_ps(f, _mm256_setzero_ps()), _mm256_set1_ps(255.f));
    return _mm256_cvttps_epi32(_mm256_round_ps(f, _MM_FROUND_TO_NEAREST_INT | _MM_FROUND_NO_EXC));
}
template<bool Video>
void pack(const float* src, uint8_t* dst, size_t w, size_t h, size_t line, size_t plane) {
    // Each shuffle lane interleaves four pixels, retaining just the low byte.
    const auto rmask = _mm256_broadcastsi128_si256(_mm_setr_epi8(
        0,-1,-1,4,-1,-1,8,-1,-1,12,-1,-1,-1,-1,-1,-1));
    const auto gmask = _mm256_broadcastsi128_si256(_mm_setr_epi8(
        -1,0,-1,-1,4,-1,-1,8,-1,-1,12,-1,-1,-1,-1,-1));
    const auto bmask = _mm256_broadcastsi128_si256(_mm_setr_epi8(
        -1,-1,0,-1,-1,4,-1,-1,8,-1,-1,12,-1,-1,-1,-1));
    for (size_t y = 0; y < h; ++y) {
        for (size_t x = 0; x < w; x += 8) {
            const float* p = src + y*line + x;
            const auto r = _mm256_shuffle_epi8(convert<Video>(p), rmask);
            const auto g = _mm256_shuffle_epi8(convert<Video>(p+plane), gmask);
            const auto b = _mm256_shuffle_epi8(convert<Video>(p+2*plane), bmask);
            const auto rgb = _mm256_or_si256(_mm256_or_si256(r,g),b);
            auto* out = dst + 3*(y*w+x);
            store4(out, _mm256_castsi256_si128(rgb));
            store4(out+12, _mm256_extracti128_si256(rgb,1));
        }
    }
}
}
extern "C" __declspec(dllexport) void pack_rgb8(const float* src, uint8_t* dst,
        size_t width, size_t height, size_t line, size_t plane, int video) {
    if (!width || (width % 8) || line < width) return;
    if (video) pack<true>(src,dst,width,height,line,plane);
    else pack<false>(src,dst,width,height,line,plane);
}
