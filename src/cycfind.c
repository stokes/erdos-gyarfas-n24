/* Cycle finder for the Conjecture Hunter (556 CEGAR). Build: clang -O2 -shared -o libcycfind.dylib cycfind.c
 *
 * find_cycles(N, adj, n, limit, out): simple cycles of length n (3 <= n <= 32, N <= 64) in the graph given by
 * neighbour bitmasks adj[0..N-1]. Writes up to `limit` cycles, n vertex ids each, into out; returns the count
 * (-1 on bad arguments). Each cycle is reported once: s = its minimum vertex, x1 < x_{n-1}.
 *
 * Meet in the middle. A cycle s,x1,...,x_{n-1} splits into P = s,x1,...,x_{L1} (L1 = n/2 edges),
 * Q = s,x_{n-1},...,x_{L1+1} (L2 = n-1-L1 edges) and the closing edge x_{L1} x_{L1+1}. With s the minimum and
 * the orientation x1 < x_{n-1} fixed, the split is unique, so each cycle is produced exactly once. Cost per start
 * is about deg^(n/2) paths instead of deg^(n-1) for a plain DFS, which matters when a colour class has no C_n.
 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct { uint64_t mask; int8_t v[33]; } path_t;
typedef struct { path_t *p; long n, cap; } plist;

static void push(plist *l, const int8_t *v, int len, uint64_t mask) {
    if (l->n == l->cap) { l->cap = l->cap ? l->cap * 2 : 4096; l->p = realloc(l->p, l->cap * sizeof(path_t)); }
    path_t *p = &l->p[l->n++];
    p->mask = mask; memcpy(p->v, v, len + 1);
}

/* all paths from s with `edges` edges through vertices > s */
static void grow(plist *l, const uint64_t *adj, int s, int edges, int8_t *v, int len, uint64_t mask) {
    if (len == edges) { push(l, v, len, mask); return; }
    uint64_t cand = adj[v[len]] & ~mask & ~((2ULL << s) - 1);       /* unused and > s */
    while (cand) {
        int w = __builtin_ctzll(cand); cand &= cand - 1;
        v[len + 1] = (int8_t)w;
        grow(l, adj, s, edges, v, len + 1, mask | (1ULL << w));
    }
}

int find_cycles(int N, const uint64_t *adj, int n, int limit, int *out) {
    if (n < 3 || n > 32 || N > 64 || N < 1) return -1;
    int L1 = n / 2, L2 = n - 1 - L1, found = 0;
    plist P = {0}, Qs = {0};
    long head[64], *next = NULL;
    for (int s = 0; s < N && found < limit; s++) {
        int8_t v[34]; v[0] = (int8_t)s;
        P.n = 0; Qs.n = 0;
        grow(&P, adj, s, L1, v, 0, 1ULL << s);
        plist *Q = &P;
        if (L2 != L1) { grow(&Qs, adj, s, L2, v, 0, 1ULL << s); Q = &Qs; }
        next = realloc(next, (Q->n + 1) * sizeof(long));
        for (int i = 0; i < 64; i++) head[i] = -1;
        for (long j = 0; j < Q->n; j++) { int e = Q->p[j].v[L2]; next[j] = head[e]; head[e] = j; }
        for (long i = 0; i < P.n && found < limit; i++) {
            uint64_t pm = P.p[i].mask;
            int a = P.p[i].v[L1], x1 = P.p[i].v[1];
            uint64_t ends = adj[a] & ~pm;
            while (ends && found < limit) {
                int b = __builtin_ctzll(ends); ends &= ends - 1;
                for (long j = head[b]; j != -1 && found < limit; j = next[j]) {
                    if ((Q->p[j].mask & pm) != (1ULL << s)) continue;   /* share only s */
                    if (!(x1 < Q->p[j].v[1])) continue;                 /* orientation */
                    int *o = out + (long)found * n;
                    for (int t = 0; t <= L1; t++) o[t] = P.p[i].v[t];
                    for (int t = L2; t >= 1; t--) o[L1 + 1 + (L2 - t)] = Q->p[j].v[t];
                    found++;
                }
            }
        }
    }
    free(P.p); free(Qs.p); free(next);
    return found;
}

/* count_cycles: the same enumeration as find_cycles, counting only; stops at `cap`. */
long count_cycles(int N, const uint64_t *adj, int n, long cap) {
    if (n < 3 || n > 32 || N > 64 || N < 1) return -1;
    int L1 = n / 2, L2 = n - 1 - L1;
    long found = 0;
    plist P = {0}, Qs = {0};
    long head[64], *next = NULL;
    for (int s = 0; s < N && found < cap; s++) {
        int8_t v[34]; v[0] = (int8_t)s;
        P.n = 0; Qs.n = 0;
        grow(&P, adj, s, L1, v, 0, 1ULL << s);
        plist *Q = &P;
        if (L2 != L1) { grow(&Qs, adj, s, L2, v, 0, 1ULL << s); Q = &Qs; }
        next = realloc(next, (Q->n + 1) * sizeof(long));
        for (int i = 0; i < 64; i++) head[i] = -1;
        for (long j = 0; j < Q->n; j++) { int e = Q->p[j].v[L2]; next[j] = head[e]; head[e] = j; }
        for (long i = 0; i < P.n && found < cap; i++) {
            uint64_t pm = P.p[i].mask;
            int a = P.p[i].v[L1], x1 = P.p[i].v[1];
            uint64_t ends = adj[a] & ~pm;
            while (ends && found < cap) {
                int b = __builtin_ctzll(ends); ends &= ends - 1;
                for (long j = head[b]; j != -1 && found < cap; j = next[j]) {
                    if ((Q->p[j].mask & pm) != (1ULL << s)) continue;
                    if (!(x1 < Q->p[j].v[1])) continue;
                    found++;
                }
            }
        }
    }
    free(P.p); free(Qs.p); free(next);
    return found;
}

/* count_edge_cycles: number of simple n-cycles that use the edge uv (uv must be present in adj), up to `cap`.
 * Such a cycle is u, v, then a path back from v to u through n-2 other vertices. Split that u..v path of n-1
 * edges, read from u, into P = u..a (L1 edges) and Q = v..b (L2 edges) joined by the edge ab, L1 + L2 = n - 2,
 * interiors disjoint and avoiding the other endpoint. The split point is fixed, so each cycle is counted once. */
static void grow_from(plist *l, const uint64_t *adj, int edges, int8_t *v, int len, uint64_t mask, uint64_t avoid) {
    if (len == edges) { push(l, v, len, mask); return; }
    uint64_t cand = adj[v[len]] & ~mask & ~avoid;
    while (cand) {
        int w = __builtin_ctzll(cand); cand &= cand - 1;
        v[len + 1] = (int8_t)w;
        grow_from(l, adj, edges, v, len + 1, mask | (1ULL << w), avoid);
    }
}

long count_edge_cycles(int N, const uint64_t *adj, int n, int u, int v, long cap) {
    if (n < 3 || n > 32 || N > 64 || u == v || !((adj[u] >> v) & 1)) return -1;
    int L1 = (n - 2) / 2, L2 = n - 2 - L1;
    plist P = {0}, Q = {0};
    int8_t buf[34];
    buf[0] = (int8_t)u; grow_from(&P, adj, L1, buf, 0, 1ULL << u, 1ULL << v);
    buf[0] = (int8_t)v; grow_from(&Q, adj, L2, buf, 0, 1ULL << v, 1ULL << u);
    long head[64], *next = malloc((Q.n + 1) * sizeof(long)), found = 0;
    for (int i = 0; i < 64; i++) head[i] = -1;
    for (long j = 0; j < Q.n; j++) { int e = Q.p[j].v[L2]; next[j] = head[e]; head[e] = j; }
    for (long i = 0; i < P.n && found < cap; i++) {
        uint64_t pm = P.p[i].mask;
        int a = P.p[i].v[L1];
        uint64_t ends = adj[a] & ~pm;
        while (ends && found < cap) {
            int b = __builtin_ctzll(ends); ends &= ends - 1;
            for (long j = head[b]; j != -1 && found < cap; j = next[j])
                if ((Q.p[j].mask & pm) == 0) found++;
        }
    }
    free(P.p); free(Q.p); free(next);
    return found;
}
