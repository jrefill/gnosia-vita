// Sizes, alignments and signs GCC and Clang must agree on: port/llvm.py compiles this with both and compares the table.
#include <cstdint>
#include <cstddef>
#include <atomic>
#include <mutex>
#include <thread>
#include <string>
#include <vector>
#include <unordered_map>
#include <functional>
#include <condition_variable>
#include <csetjmp>
#include <pthread.h>
struct B{int a:3;unsigned b:9;char c;short d:5;}; struct E{}; struct D:E{E e;int x;}; enum S1{q1}; enum S2{q2=300}; enum S3{q3=-1,q4=200};
struct V{virtual ~V();char c;}; struct V2:V{char d;}; struct P{double d;char c;}; struct [[gnu::packed]] K{char a;long long b;}; union U{long long l;char c[9];};
thread_local int emulated; int *use() { return &emulated; }
extern "C" { extern const int TABLE[]; const int TABLE[] = {(char)-1<0,(wchar_t)-1<0,sizeof(long),sizeof(long double),alignof(long double),alignof(long long),alignof(max_align_t),sizeof(max_align_t),sizeof(B),sizeof(D),sizeof(S1),sizeof(S2),sizeof(S3),sizeof(V),sizeof(V2),sizeof(P),sizeof(K),sizeof(U),alignof(U),
sizeof(int_fast8_t),sizeof(int_fast16_t),sizeof(int_fast32_t),sizeof(std::mutex),sizeof(std::thread),sizeof(std::string),sizeof(std::vector<int>),sizeof(std::unordered_map<int,int>),sizeof(std::function<void()>),sizeof(std::condition_variable),sizeof(std::atomic<long long>),alignof(std::atomic<long long>),sizeof(jmp_buf),sizeof(pthread_t),sizeof(std::once_flag),sizeof(void(V::*)()),sizeof(int V::*),sizeof(time_t),sizeof(bool),offsetof(P,c),offsetof(D,x)};
}
