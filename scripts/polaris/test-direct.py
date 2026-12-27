"""Test aligned and tail reads, top-k pruning with monotonically decreasing penalties.
Usage: python -B scripts/polaris/test-direct.py <llama tree> <sd tree>. Requires MinGW g++ on PATH."""
from pathlib import Path
import sys,tempfile,subprocess
llama,sd=map(Path,sys.argv[1:])
def extract(src,begin,end):
    t=src.read_text(encoding='utf8')
    i=t.index(begin)
    return t[i:t.index(end,i)]
k=extract(llama/'common/sampling.cpp','bool common_sampler_top_k_logits(', 'std::string common_sampler_print')
r=extract(sd/'src/model_loader.cpp','#ifdef _WIN32\n#ifndef NOMINMAX','/*====')
src=r'''
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <random>
#include <vector>
int hits=0;
#define LOG_WARN(...) do{ std::puts("read fallback"); }while(0)
#define LOG_INFO(...) ++hits
struct llama_token_data{int32_t id;float logit;float p;};
''' + k + '\n'+r+r'''
int main() {
    std::mt19937 g(1234321);
    std::vector<char> a(17*1024*1024+53);
    for(auto &v:a) v=static_cast<char>(g());
    const std::string name="unaligned.bin";
    {std::ofstream f(name,std::ios::binary); f.write(a.data(),a.size());assert(f.good());}
    {
        polaris_tensor_reader f;f.open(name);
        for(size_t off:{0,1,97,4095,4096,99237}){
            for(size_t len:{size_t(1),size_t(4621),size_t(4194311),a.size()-off}){
                std::vector<char> out(len);
                assert(f.read_at(out.data(),len,off,name));
                assert(std::memcmp(a.data()+off,out.data(),len)==0);
            }
        }
        assert(hits==1);
        char v[2];
        assert(!f.read_at(v,2,a.size()-1,name));
    }
    {
        _putenv_s("NEKKO_DISABLE_DIRECT_IO","1");
        polaris_tensor_reader f;f.open(name);char v[6];
        assert(!f.read_at(v,6,0,name));
    }
    for(int iter=0;iter<4096;iter++){
        int n = iter%128==0 ? 248320 : 512+int(g()%2000), top=1+int(g()%64), last=int(g()%65);
        std::vector<float> logits(n);
        std::vector<int> hist(n);
        for(auto &x:logits) x=(int(g()%(iter%2?13:4096))-7)*0.125f;
        for(int j=0;j<last;j++)hist[g()%n]++;
        std::vector<llama_token_data> full, cut;
        for(int i=0;i<n;i++)full.push_back({i,logits[i],0});
        assert(common_sampler_top_k_logits(logits.data(),n,top+last,cut));
        auto eval=[&](auto &arr) {
            for (auto &v:arr)if(hist[v.id]){
                if (iter%2) v.logit = v.logit>0?v.logit/1.1f:v.logit*1.1f;
                v.logit-=1.5f+(iter%3?hist[v.id]*0.3f:0.0f);
            }
            std::partial_sort(arr.begin(),arr.begin()+top,arr.end(),[](auto &x,auto &y){return x.logit>y.logit;});
        };
        eval(full);eval(cut);
        for(int i=0;i<top;i++)assert(full[i].id==cut[i].id && full[i].logit==cut[i].logit);
    }
    puts("24 direct reads, EOF + opt-out, 4096 top-k comparisons OK");
}
'''
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/'checks.cpp'
    path.write_text(src,encoding='utf8')
    subprocess.run(['g++','-O3','-march=haswell','-std=c++17',path,'-o',path.with_suffix('.exe')],check=True)
    subprocess.run([path.with_suffix('.exe')],cwd=tmp,check=True)
