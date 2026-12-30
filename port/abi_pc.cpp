// Two halves, each built by GCC and by Clang and linked in every pairing (port/clang_pc.py): sizes, alignments, a shared
// thread-local, virtual calls and an exception crossing from one half to the other must agree.
#include <cstdio>
#include <stdexcept>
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
static const int TABLE[] = {(char)-1<0,(wchar_t)-1<0,sizeof(long),sizeof(long double),alignof(long double),alignof(long long),alignof(max_align_t),sizeof(max_align_t),sizeof(B),sizeof(D),sizeof(S1),sizeof(S2),sizeof(S3),sizeof(V),sizeof(V2),sizeof(P),sizeof(K),sizeof(U),alignof(U),
sizeof(int_fast8_t),sizeof(int_fast16_t),sizeof(int_fast32_t),sizeof(std::mutex),sizeof(std::thread),sizeof(std::string),sizeof(std::vector<int>),sizeof(std::unordered_map<int,int>),sizeof(std::function<void()>),sizeof(std::condition_variable),sizeof(std::atomic<long long>),alignof(std::atomic<long long>),sizeof(jmp_buf),sizeof(pthread_t),sizeof(std::once_flag),sizeof(void(V::*)()),sizeof(int V::*),sizeof(time_t),sizeof(bool),offsetof(P,c),offsetof(D,x)};
[[gnu::cold]] inline int chilly(int x) { return std::to_string(x).size(); }  // both halves emit it: the linker must merge them
struct Base { virtual ~Base() {} virtual int get(double, V2 *) = 0; };
struct Error { int code; std::string text; };
int thrower(Base *, std::string &); extern thread_local int shared; const int *other(int &);
#if PART == 1
V::~V() {}
struct Impl : Base { int get(double d, V2 *) override { return int(d*2); } };
int main() {
    int n; const int *o = other(n); Impl i; std::string s = "a"; int got = 0; shared = 5;
    try { thrower(&i, s); } catch (const Error &e) { got = e.code + int(e.text.size()); }
    try { thrower(nullptr, s); } catch (const std::runtime_error &e) { got += 1000; }
    int same = 0; std::thread([&] { same = shared == 7; }).join();
    chilly(1); printf("%d %d %s %d|", got, same, s.c_str(), chilly(1));
    for (int x : TABLE) printf("%d ", x);
    printf("|"); for (int k = 0; k < n; k++) printf("%d ", o[k]);
}
#else
thread_local int shared = 7;
const int *other(int &n) { chilly(1); n = sizeof TABLE/sizeof *TABLE; return TABLE; }
int thrower(Base *b, std::string &s) { s += "bcdefghijklmnopqrstuvwxyz"; if (!b) throw std::runtime_error("x"); throw Error{b->get(21, nullptr) + shared, s}; }
#endif
