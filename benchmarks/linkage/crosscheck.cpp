// Independent rectangular solve and integer optimality check for the pinned study.
// Each input word is a set of prediction positions that hit one revised label set.
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <string_view>
#include <stdexcept>
#include <utility>
#include <vector>

namespace {
constexpr int n = 50, m = 108;
using Mask = std::uint64_t;
using Column = std::array<Mask, n>;
using Values = std::array<int, n + 1>;
using Costs = std::array<Values, n + 1>;

void require(bool ok) {
    if (!ok) throw std::runtime_error("invalid input or assignment certificate");
}

int solve(const Costs &cost, int count, int direction) {
    // A minimum-cost injection of count exceptional labels into 50 row slots.
    Values owners{}, previous{}, label_price{}, row_price{};
    for (int t = 1; t <= count; ++t) {
        Values distance;
        distance.fill(100000);
        std::array<bool, n + 1> used{};
        owners[0] = t;
        int x = 0;
        do {
            used[x] = true;
            int j = owners[x], step = 100000, next = 0;
            for (int i = 1; i <= n; ++i) {
                if (used[i]) continue;
                int delta = direction * cost[j][i] - row_price[i] - label_price[j];
                if (delta < distance[i]) {
                    distance[i] = delta;
                    previous[i] = x;
                }
                if (distance[i] < step || (distance[i] == step && owners[i] == 0)) {
                    step = distance[i];
                    next = i;
                }
            }
            require(next > 0);
            for (int i = 0; i <= n; ++i) {
                if (used[i]) {
                    label_price[owners[i]] += step;
                    row_price[i] -= step;
                } else distance[i] -= step;
            }
            x = next;
        } while (owners[x] != 0);
        do {
            owners[x] = owners[previous[x]];
            x = previous[x];
        } while (x != 0);
    }
    // Explicit primal, dual, capacity and edge checks, including unused slots.
    int primal = 0, dual = 0;
    Values occupied{};
    for (int i = 1; i <= n; ++i) {
        int j = owners[i];
        require(j >= 0 && j <= count && row_price[i] <= 0);
        ++occupied[j];
        if (j) primal += direction * cost[j][i];
        dual += row_price[i];
    }
    for (int j = 1; j <= count; ++j) {
        require(occupied[j] == 1);
        dual += label_price[j];
        for (int i = 1; i <= n; ++i)
            require(label_price[j] + row_price[i] <= direction * cost[j][i]);
    }
    require(primal == dual);
    return direction * primal;
}

std::pair<int, int> range(const Column &left, const Column &right) {
    // Default is the most frequent target set in the class. Repeated payoff
    // vectors can be dropped exactly, even when the label sets differ.
    Mask wins = left[0] & ~right[0], losses = right[0] & ~left[0];
    int base = __builtin_popcountll(wins) - __builtin_popcountll(losses);
    int count = 0;
    Costs cost;
    for (int j = 1; j < n; ++j) {
        Mask a = left[j] & ~right[j], b = right[j] & ~left[j];
        if (a == wins && b == losses) continue;
        ++count;
        for (int i = 1; i <= n; ++i) {
            Mask bit = Mask(1) << (i - 1);
            cost[count][i] = int(bool(a & bit)) - int(bool(b & bit))
                           - int(bool(wins & bit)) + int(bool(losses & bit));
        }
    }
    if (!count) return {base, base};
    return {base + solve(cost, count, 1), base + solve(cost, count, -1)};
}
}

int main(int argc, char **argv) {
    const bool by_block = argc == 2 && std::string_view(argv[1]) == "--blocks";
    require(argc == 1 || by_block);
    std::ios::sync_with_stdio(false);
    std::vector<std::pair<int,int>> pairs;
    for (int i = 0; i < m - 1; ++i)
        for (int j = i + 1; j < m; ++j)
            if (j == m - 1 || j <= 102 || i >= 103) pairs.emplace_back(i,j);
    std::vector<std::pair<int,int>> totals(pairs.size());
    for (int block = 0; block < 1000; ++block) {
        std::array<Column,m> columns;
        static_assert(sizeof(columns) == 8 * m * n);
        require(bool(std::cin.read(reinterpret_cast<char*>(columns.data()),sizeof(columns))));
        for (auto &col : columns) for (Mask word : col) require(!(word >> n));
        for (std::size_t k = 0; k < pairs.size(); ++k) {
            auto [i,j] = pairs[k];
            auto [lo,hi] = range(columns[i],columns[j]);
            if (by_block) {
                // Offset both signed endpoints into [0,100] for portable bytes.
                std::cout.put(static_cast<char>(lo + n));
                std::cout.put(static_cast<char>(hi + n));
            }
            totals[k].first += lo;
            totals[k].second += hi;
        }
        if ((block+1)%100 == 0) std::cerr << "Verified blocks " << block+1 << '\n';
    }
    require(std::cin.peek() == std::char_traits<char>::eof());
    if (by_block) return std::cout ? 0 : 1;
    for (std::size_t k = 0; k < pairs.size(); ++k)
        std::cout << pairs[k].first << ' ' << pairs[k].second << ' '
                  << totals[k].first << ' ' << totals[k].second << '\n';
}
