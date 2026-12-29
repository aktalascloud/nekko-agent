// Link against the same llama and llama-common as the local server.
#include "llama.h"
#include "sampling.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <random>
#include <vector>

static void apply(std::vector<llama_token_data> & values, int k, int n,
                  const std::vector<llama_logit_bias> & bans, const std::vector<int> & history) {
    auto * bias = llama_sampler_init_logit_bias(n, static_cast<int>(bans.size()), bans.data());
    auto * penalties = llama_sampler_init_penalties(n, static_cast<int>(history.size()), 1.0f, 0.0f, 1.5f);
    auto * top = llama_sampler_init_top_k(k);
    for (int token : history) llama_sampler_accept(penalties, token);
    llama_token_data_array candidates{values.data(), values.size(), -1, false};
    for (auto * sampler : {bias, penalties, top}) {
        llama_sampler_apply(sampler, &candidates);
        llama_sampler_free(sampler);
    }
    values.resize(candidates.size);
}

int main() {
    std::mt19937 rng(777);
    int count = 0;
    for (const int n : {256, 4096, 248320}) {
        std::vector<float> logits(n);
        for (int rep = 0; rep < (n == 248320 ? 24 : 512); ++rep) {
            for (auto & l : logits) {
                l = (static_cast<int>(rng() % 20001) - 10000) / 1024.0f;
                if (rep % 2) l = std::round(l);
            }
            const int k = rep % 3 == 0 ? 1 : rep % 3 == 1 ? 20 : 60;
            const int highest = static_cast<int>(std::max_element(logits.begin(), logits.end()) - logits.begin());
            const std::vector<llama_logit_bias> bans{
                {highest, -INFINITY}, {0, -INFINITY}, {n - 1, -INFINITY}, {highest, -INFINITY}};
            std::vector<int> history(64);
            for (int & id : history) id = static_cast<int>(rng() % n);
            std::vector<llama_token_data> full, sparse;
            for (int i = 0; i < n; ++i) full.push_back({i, logits[i], 0});
            if (!common_sampler_top_k_logits(logits.data(), n, k + 68, sparse)) return 1;
            apply(full, k, n, bans, history);
            apply(sparse, k, n, bans, history);
            if (full.size() != sparse.size()) return 2;
            for (size_t i = 0; i < full.size(); ++i) {
                if (full[i].id != sparse[i].id || full[i].logit != sparse[i].logit) {
                    std::fprintf(stderr, "Mismatch at n=%d rep=%d rank=%zu\n", n, rep, i);
                    return 3;
                }
            }
            ++count;
        }
    }
    std::printf("%d full and sparse candidate lists matched\n", count);
}
