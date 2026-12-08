from graphviz import Digraph
from revuz import DFA, State, group_str
from pathlib import Path
from collections import deque
from typing import Collection
import math
import os
import sys
import random
import time

class RandomLanguageGen:
    def __init__(self, wordlen_min, wordlen_max, size_min, size_max, alphabet_size_min, alphabet_size_max, exponent = 1, seed = None):
        self.random = random.Random(seed)
        self.wordlen_min = wordlen_min
        self.wordlen_max = wordlen_max
        self.size_min = size_min
        self.size_max = size_max
        self.alphabet_size_min = alphabet_size_min
        self.alphabet_size_max = alphabet_size_max
        self.exponent = exponent

    def __iter__(self):
        return self

    def __next__(self):
        alphabet = [i for i in range(1, self.random.randint(self.alphabet_size_min, self.alphabet_size_min) + 1)]
        l = set()
        size = self.random.randint(self.size_min, self.size_max)
        tries = 0
        max_tries_factor = 2 ** self.exponent
        while len(l) < size and not tries > max_tries_factor * size:
            wordlen = int(math.pow(self.random.random() * math.pow(self.wordlen_max - self.wordlen_min, self.exponent), 1/self.exponent)) + self.wordlen_min
            word = ()
            for _ in range(wordlen):
                word += (alphabet[self.random.randint(0, len(alphabet) - 1)],)
            l.add(word)
            tries += 1
        return l


class TupleState:
    def __init__(self, id: tuple[int, int], sentinel: "TupleState | None", successors: dict[int, "TupleState"] | None = None):
        if successors is None:
            successors = {}
        self.succ = successors
        self.id = id
        # if sentinel is None, then final has to be false, because this state
        #   (self) is the sentinel state (which can never be final)
        self.sentinel = sentinel if sentinel else self
        self.parents: dict["TupleState", set[int]] = {}
        # a height of -1 means the height of this state is undefined.
        self.height = -1

    def add_succ(self, char: int, succ: "TupleState"):
        # either this node has no successor for this character or the successor is the same
        assert char not in self.succ or self.succ[char] == succ
        self.succ[char] = succ

    def update_succ(self, char: int, succ: "TupleState"):
        assert char in self.succ
        self.succ[char] = succ

    def add_parent(self, parent: "TupleState", character: int):
        if parent in self.parents:
            self.parents[parent].add(character)
        else:
            self.parents[parent] = set([character])

    def set_height(self, height: int):
        self.height = max(self.height, height)

    def next(self, char: int):
        return self.succ.get(char, self.sentinel)

    def __repr__(self):
        return "State(" + str(self.id) + ")"

    def __str__(self):
        return str(self.id)

class DFCA(DFA):
    def __init__(self, alphabet_labels = None):
        super().__init__(alphabet_labels = alphabet_labels)
        self.l = 0
        self.alphabet: list[int] = []
        self.initial: State | None = None
        self.allstates: set[State] = set()
        self.finalstates: set[State] = set()
        self.kind = "DFCA"
        self.alphabet_labels = alphabet_labels

        # Mapping from state to the minimal length of a word that leads to a final state
        # Required for efficiently decoding the language that this DFCA represents
        self.min_length_to_final: dict[State, int] = {}

    def from_lang(self, language: Collection[tuple[int, ...]]):
        minimizer = dfcaMinimizer()
        minimizer.from_lang(language)
        minimizer.minimize()
        self.from_minimizer(minimizer)

    def from_minimizer(self, minimizer: "dfcaMinimizer"):
        count = 1
        visited: set[TupleState] = set()
        sentinel = State(len(minimizer.allstates) - 1, None, False)
        self.allstates.add(sentinel)
        queue: deque[TupleState] = deque([minimizer.initial])
        tuple_state_to_state: dict[TupleState, State] = {minimizer.initial: State(0, sentinel, minimizer.initial in minimizer.finalstates)}

        # translate the tuple-automaton to a normal one
        while queue:
            tuplestate = queue.popleft()
            if tuplestate in visited:
                continue
            new_state = tuple_state_to_state[tuplestate]
            self.allstates.add(new_state)
            for char in minimizer.alphabet:
                succ = tuplestate.next(char)
                if succ in minimizer.sentinels:
                    tuple_state_to_state[succ] = sentinel
                    continue
                if succ not in tuple_state_to_state:
                    new_succ = State(count, sentinel, tuplestate in minimizer.finalstates)
                    count += 1
                    tuple_state_to_state[succ] = new_succ
                else:
                    new_succ = tuple_state_to_state[succ]
                new_state.succ[char] = new_succ
                new_succ.add_parent(new_state, char)
                queue.append(succ)
            if tuplestate in minimizer.finalstates:
                self.finalstates.add(new_state)
            visited.add(tuplestate)
        if sentinel not in visited:
            self.allstates.remove(sentinel)

        self.initial = tuple_state_to_state[minimizer.initial]
        self.l = minimizer.l

        self.alphabet = minimizer.alphabet

        # this is needed to decode this dfca efficiently
        for tuplestate in minimizer.state_to_i_in_D:
            if tuplestate not in tuple_state_to_state:
                continue
            state = tuple_state_to_state[tuplestate]
            self.min_length_to_final[state] = minimizer.state_to_i_in_D[tuplestate]

    def decode(self) -> set[tuple[int, ...]]:
        res: set[tuple[int, ...]] = set()
        assert self.initial is not None
        stack: list[tuple[State, tuple[int, ...]]] = [(self.initial, ())]

        while stack:
            state, prefix = stack.pop()
            min_dist = self.min_length_to_final[state]
            if min_dist == -1:
                continue
            assert (state in self.finalstates) == (min_dist == 0)
            if state in self.finalstates:
                res.add(prefix)
            if len(prefix) > self.l - min_dist or len(prefix) == self.l:
                continue
            for char in state.succ:
                stack.append((state.succ[char], prefix + (char,)))
        return res

class dfcaMinimizer:
    def __init__(self):
        self.l = 0
        self.n = 0
        self.S = {}
        self.D = []
        self.state_to_i_in_D = {}
        self.alphabet: list[int] = []
        self.min_word_to: dict[TupleState, tuple[int, ...]] = {}

    def from_lang(self, language: Collection[tuple[int, ...]]):
        dfa = DFA()
        self.l = max(map(len, language)) if len(language) > 0 else 0
        dfa.from_lang(language)
        self.alphabet = list(dfa.alphabet)
        dfa.revuz()

        self.sentinels: list[TupleState] = []
        for i in range(self.l + 1, 0, -1):
            self.sentinels.append(TupleState((dfa.sentinel.id, i), self.sentinels[-1] if len(self.sentinels) > 0 else None))
        self.sentinels.reverse() # the states [(s, 1), ... , (s, l + 1)] where s represents the sentinel state in the original dfa. We don't need (s, 0) because we assume the initial state is not a sink
        # therefore self.sentinels[i] corresponds to the state (s, i + 1)
        minimal_sentinel_touched = len(self.sentinels) - 1
        self.initial = TupleState((0,0), self.sentinels[0], {})
        self.allstates: set[TupleState] = set([self.initial] + self.sentinels)
        self.tuple_to_state = {s.id: s for s in self.allstates}
        self.finalstates: set[TupleState] = set()

        self.n = dfa.sentinel.id + 1

        # depth-first traversal to convert dfa into product automaton with B
        # mapping from state to a set of its parents and its depth
        curr_states: list[tuple[State, tuple[TupleState, int] | None, int]] = [(dfa.initial, None, 0)]
        while curr_states:
            curr_state, parent_or_none, depth = curr_states.pop()

            sid = (curr_state.id, depth)
            if sid in self.tuple_to_state:
                newstate = self.tuple_to_state[sid]
            else:
                newstate = TupleState(sid, self.sentinels[depth], {})
                self.tuple_to_state[sid] = newstate
                self.allstates.add(newstate)
            if parent_or_none:
                parent, char = parent_or_none
                newstate.add_parent(parent, char)
                parent.add_succ(char, newstate)

            if curr_state in dfa.finalstates:
                self.finalstates.add(newstate)
            chars = set(self.alphabet)
            for char in curr_state.succ:
                chars.remove(char)
                succ = curr_state.succ[char]
                curr_states.append((succ, (newstate, char), depth + 1))
            if chars:
                minimal_sentinel_touched = min(minimal_sentinel_touched, depth)

        # print(f"{minimal_sentinel_touched = }")

        # cleanup unreachable sentinel states
        for i in range(minimal_sentinel_touched):
            del self.tuple_to_state[self.sentinels[i].id]
            self.allstates.remove(self.sentinels[i])
        self.sentinels = self.sentinels[minimal_sentinel_touched:]
        # If the language is empty, the sentinels must also include the initial state
        if len(language) == 0:
            self.sentinels.append(self.initial)

    def decode(self) -> set[tuple[int, ...]]:
        res = set()
        def traverse(state: TupleState, prefix: tuple[int, ...]):
            nonlocal res
            min_dist = self.state_to_i_in_D[state]
            if min_dist == -1: # we are in a sink state
                return
            if min_dist == 0: # we are in a final state
                res.add(prefix)
            if len(prefix) > self.l - min_dist or len(prefix) == self.l:
                return
            for char in state.succ:
                next_state = state.succ[char]
                traverse(next_state, prefix + (char,))
        traverse(self.initial, ())
        return res

    def visualize(self, name: str = "DFCA-Minimizer", directory: str = "graphs"):
        dot = Digraph(engine="fdp", name=name, directory=directory)
        dot.graph_attr["maxiter"] = "100"
        for state in self.allstates:
            iden = str(state)
            dot.node(iden, iden, peripheries="2" if state in self.finalstates else "1")
        for state in self.allstates:
            iden = str(state)
            mapping: dict[TupleState, set[int]] = {}
            for char in state.succ:
                succ = state.next(char)
                if succ in mapping:
                    mapping[succ].add(char)
                else:
                    mapping[succ] = set([char])
            for succ in mapping:
                dot.edge(str(state), str(succ), group_str(mapping[succ]))
        dot.render(view=True)

    def calc_D(self) -> list[set[TupleState]]:
        current_states: set[TupleState] = set(self.finalstates)
        dist_to_final = 0
        self.D: list[set[TupleState]] = [set() for _ in range(self.l + 2)]
        visited: set[TupleState] = set()
        while len(current_states) > 0:
            next_states = set()
            while len(current_states) > 0:
                q = current_states.pop()
                if q in visited:
                    continue
                visited.add(q)
                assert dist_to_final <= self.l
                self.D[dist_to_final + 1].add(q) # TODO add bounds check here as assertion
                for parent in q.parents:
                    if parent in visited:
                        continue
                    next_states.add(parent)
            current_states = set(next_states)
            dist_to_final += 1

        self.D[0] = set(map(lambda x: x, self.sentinels)) # D_(-1)

        return self.D

    def calc_S(self):
        # step 1
        self.calc_D()
        self.state_to_i_in_D: dict[TupleState, int] = {}
        for i in range(len(self.D)):
            for state in self.D[i]:
                self.state_to_i_in_D[state] = i - 1

        self.S: dict[TupleState, set[TupleState]] = {}
        # step 2z (I made this one up)
        for q in self.allstates:
            self.S[q] = set([q])
        # step 2a
        for i in range(self.l+1):
            tid1 = (self.n-1, i)
            if tid1 not in self.tuple_to_state:
                continue
            for j in range(i, self.l + 2):
                tid2 = (self.n-1, j)
                if tid2 not in self.tuple_to_state:
                    continue
                self.update_similarity(self.tuple_to_state[tid1], self.tuple_to_state[tid2])
        # step 2b
        for i in range(self.l+1):
            tid = (self.n - 1, self.l + 1 - i)
            if tid not in self.tuple_to_state:
                continue
            for j in range(i, self.l + 1):
                for alpha in self.D[j + 1]: # careful! off by one error if not adding 1
                    if alpha == tid:
                        continue
                    self.update_similarity(alpha, self.tuple_to_state[tid])
        # step 3
        lists: list[list[TupleState]] = [[] for _ in range(self.l + 2)]
        # step 4
        for alpha in reversed(self.states_ordered()):
            if alpha.id[0] == self.n - 1:
                continue
            i = self.state_to_i_in_D[alpha]
            for beta in lists[i + 1]:
                similar = True
                for char in self.alphabet:
                    beta_n = beta.next(char)
                    alpha_n = alpha.next(char)
                    if not self.similar(beta_n, alpha_n):
                        similar = False
                        break
                if similar:
                    self.update_similarity(beta, alpha)
            lists[i + 1].append(alpha)

        return self.S

    def minimize(self):
        S = self.calc_S()
        i = 0
        q = [self.initial]
        T = {t: None for t in self.states_ordered()}
        x: list[tuple[int, ...]] = [()]
        while True:
            for state in self.S[q[-1]]:
                if state in T:
                    del T[state]
            if len(T) == 0:
                break
            i += 1
            q_i = next(iter(T))
            q.append(q_i)
            x.append(self.min_word_to_set(self.S[q_i]))
        if verbose:
            print(f"maximal dissimilar sequence: {x}")
        m = i
        self.allstates = set(q)
        for state in set(self.finalstates):
            if state not in self.allstates:
                self.finalstates.remove(state)
        for q_i in q:
            for char in self.alphabet:
                successor = q_i.next(char)
                if char in q_i.succ:
                    del q_i.succ[char]
                for j in range(m + 1):
                    if successor in self.S[q[j]]:
                        q_i.add_succ(char, q[j])
                        break

    def gen_min_words(self):
        curr_states = deque([self.initial])

        self.min_word_to[self.initial] = ()

        def update_minimal_word_for(state, word):
            if state in self.min_word_to:
                self.min_word_to[state] = pseudolexicographical_min(word, self.min_word_to[state])
            else:
                self.min_word_to[state] = word

        while curr_states:
            curr_state = curr_states.pop()
            prefix = self.min_word_to[curr_state]
            chars = set(self.alphabet)
            for char in curr_state.succ:
                succ = curr_state.succ[char]
                chars.remove(char)
                if succ in self.min_word_to and len(self.min_word_to[succ]) <= len(prefix):
                    continue
                curr_states.appendleft(succ)
                word = prefix + (char,)
                update_minimal_word_for(succ, word)
            if chars:
                if curr_state.sentinel in self.min_word_to and len(self.min_word_to[curr_state.sentinel]) <= len(prefix):
                    continue
                curr_states.appendleft(curr_state.sentinel)
                update_minimal_word_for(curr_state.sentinel, prefix + (min(chars),))

    def min_word_to_set(self, states: set[TupleState]) -> tuple[int, ...]:
        assert len(states) >= 1
        if not self.min_word_to:
            self.gen_min_words()
        states_iter = iter(states)
        min_word = self.min_word_to[next(states_iter)]
        for state in states_iter:
            min_word = pseudolexicographical_min(self.min_word_to[state], min_word)
        return min_word

    def update_similarity(self, state1: TupleState, state2: TupleState):
        if less(state1.id, state2.id) or state1 == state2:
            if state1 in self.S:
                self.S[state1].add(state2)
            else:
                self.S[state1] = set([state2])
        if less(state2.id, state1.id) or state2 == state1:
            if state2 in self.S:
                self.S[state2].add(state1)
            else:
                self.S[state2] = set([state1])

    def similar(self, state1: TupleState, state2: TupleState):
        if state1 == state2: return True
        if less(state1.id, state2.id):
            return state2 in self.S[state1]
        return state1 in self.S[state2]

    def states_ordered(self):
        def swap(t: tuple[int, int]):
            return (t[1], t[0])
        return list(sorted(self.allstates, key=lambda x: swap(x.id))) # sort the states in the order definied by the paper

def pseudolexicographical_min(word1: tuple[int, ...], word2: tuple[int, ...]):
    if len(word1) > len(word2):
        return word2
    if len(word2) > len(word1):
        return word1
    # len(word1) == len(word2)
    for i in range(len(word1)):
        if word1[i] > word2[i]:
            return word2
        if word2[i] > word1[i]:
            return word1
    # word1 == word2
    return word1

def less(tup1: tuple[int, int], tup2: tuple[int, int]):
    return tup1[1] <= tup2[1] if tup1[1] != tup2[1] else tup1[0] <= tup2[0]

def lang_to_str_lang(lang: set[tuple[int, ...]], mapping: dict[int, str]):
    res = set()
    for w in lang:
        new_w = ""
        for char in w:
            new_w += mapping[char]
        res.add(new_w)
    return res

def randomized(**kwargs):
    output: str | None = kwargs["outputlocation"]
    output_path: Path | None = None
    visualize: bool = kwargs["visualize"]
    if output:
        if not os.path.isdir(output):
            print("--outputlocation must be a directory if the randomized subcommand is used")
            exit(1)
        output_path = Path(output)
    import random
    random.seed(42)
    alphabet = [0, 1]
    labels = {0: "a", 1: "b"}
    num_states_dfa = 0
    num_states_dfca = 0
    num_states_prefixtree = 0
    num_langs = 0
    minlen = 0
    maxlen = 20
    minsize = 0
    maxsize = 10
    # uniform word-lengths between minlen and maxlen
    langiter = RandomLanguageGen(minlen, maxlen, minsize, maxsize, 2, 2)
    for i in range(100):
        l = next(langiter)

        if verbose:
            print("=== Case begin ===")
            print(f"language: {l}")
        new_kwargs = dict(kwargs)
        new_kwargs["outputlocation"] = str(output_path / f"rand_test_{i}") if output_path else None
        res = run_algos(l, labels, **new_kwargs)
        if res:
            states_prefixtree, states_dfa, states_dfca = res
            num_states_prefixtree += states_prefixtree
            num_states_dfa += states_dfa
            num_states_dfca += states_dfca

        num_langs += 1
    print("Results uniformly distributed word length:")
    print("object      | avg number of states")
    print(f"Prefix-Tree | {num_states_prefixtree/num_langs:3.1f}")
    print(f"min. DFA    | {num_states_dfa/num_langs:3.1f}")
    print(f"min. DFCA   | {num_states_dfca/num_langs:3.1f}")

    num_states_dfa = 0
    num_states_dfca = 0
    num_states_prefixtree = 0
    num_langs = 0
    # length is not uniformely distributed: more long words, fewer short ones
    langiter = RandomLanguageGen(minlen, maxlen, minsize, maxsize, 2, 2, 7)
    for i in range(100):
        l = next(langiter)
        if verbose:
            print("=== Case begin ===")
            print(f"language: {l}")
        new_kwargs = dict(kwargs)
        new_kwargs["outputlocation"] = str(output_path / f"rand_test_{i}") if output_path else None
        res = run_algos(l, labels, **new_kwargs)
        if res:
            states_prefixtree, states_dfa, states_dfca = res
            num_states_prefixtree += states_prefixtree
            num_states_dfa += states_dfa
            num_states_dfca += states_dfca

        num_langs += 1
    print("Results non-uniformly distributed word length:")
    print("object      | avg number of states")
    print(f"Prefix-Tree | {num_states_prefixtree/num_langs:3.1f}")
    print(f"min. DFA    | {num_states_dfa/num_langs:3.1f}")
    print(f"min. DFCA   | {num_states_dfca/num_langs:3.1f}")

def from_directory(directory: str, **kwargs):
    d = Path(directory)
    lang: set[tuple[int, ...]] = set()
    line_to_int: dict[str, int] = {}
    counter = 0
    for file in os.listdir(d):
        if not os.path.isfile(d / file):
            continue
        if not file.startswith("sas_plan."):
            continue
        with open(d/file, "r") as f:
            word: tuple[int, ...] = ()
            for line in f:
                l = line.strip()
                if l.startswith(";"):
                    continue
                if l in line_to_int:
                    char = line_to_int[l]
                else:
                    char = counter
                    line_to_int[l] = char
                    counter += 1
                word += (char,)
        lang.add(word)
    run_algos(lang, alphabet_labels={line_to_int[k]: k for k in line_to_int}, **kwargs)

def from_args(arg: list[str], **kwargs):
    run_algos(*strlang_to_lang_labels(set(arg)), **kwargs)

def strlang_to_lang_labels(strlang: set[str]) -> tuple[set[tuple[int, ...]], dict[int, str]]:
    counter = 0
    reslang = set()
    invlabels = {}
    for w in sorted(strlang):
        new_w = ()
        for char in w:
            if char not in invlabels:
                invlabels[char] = counter
                counter += 1
            new_w = new_w + (invlabels[char],)
        reslang.add(new_w)
    reslabels = {invlabels[k]: k for k in invlabels}
    return reslang, reslabels

def stats_to_csv(stats: dict[str, int], directory: Path, filename: str):
    directory.mkdir(parents=True, exist_ok=True)
    print(f"saving stats to file \"{(directory/filename).absolute()}\"")
    with open(directory / filename, "w+") as f:
        for key in stats:
            f.write(key + "," + str(stats[key]) + "\n")

def run_algos(lang: set[tuple[int, ...]], alphabet_labels: dict[int, str], **kwargs) -> tuple[int, int, int] | None:
    graph_output = kwargs["graph_output"]
    stats_output = kwargs["stats_output"]
    outputlocation = kwargs["outputlocation"]
    visualize = kwargs["visualize"]
    assert (not graph_output and not visualize) or outputlocation is not None
    time_prefixtree = time.perf_counter_ns()
    dfa = DFA(alphabet_labels)
    dfa.from_lang(lang)
    time_prefixtree = time.perf_counter_ns() - time_prefixtree
    states_prefixtree = len(dfa.allstates)
    if verbose: print(f"number of states in prefix tree: {states_prefixtree}")
    time_dfa = time.perf_counter_ns()
    dfa.revuz()
    time_dfa = time.perf_counter_ns() - time_dfa + time_prefixtree
    l_revuz = dfa.decode()
    states_dfa = len(dfa.allstates)
    if verbose: print(f"number of states in minimal DFA: {states_dfa}")
    dfcaMin = dfcaMinimizer()
    time_dfca = time.perf_counter_ns()
    dfcaMin.from_lang(lang)
    dfcaMin.minimize()
    time_dfca = time.perf_counter_ns() - time_dfca
    dfca = DFCA(alphabet_labels)
    dfca.from_minimizer(dfcaMin)
    l_revuz = dfa.decode()
    states_dfca = len(dfca.allstates)
    if verbose: print(f"number of states in minimal DFCA: {states_dfca}")
    l_dfca = frozenset(dfca.decode())
    expected = frozenset(lang)
    if l_dfca != expected:
        print(f"error: decoding the dfca of language l = {expected} did not result in l, resulted in {l_dfca} (DFCA)")
        dfca.visualize()
        dfcaMin.visualize()
    if l_revuz != expected:
        print(f"error: decoding the dfca of language l = {expected} did not result in l, resulted in {l_revuz} (DFA)")
        dfa.visualize()

    if graph_output:
        assert outputlocation
        if states_dfca < 1000:
            dfca.to_dot_file(Path(outputlocation))
        else:
            print("did not write dfca because it has too many states (>= 1000)", file=sys.stderr)
        if states_dfa < 1000:
            dfa.to_dot_file(Path(outputlocation))
        else:
            print("did not write dfa because it has too many states (>= 1000)", file=sys.stderr)

    if stats_output:
        n = lambda x: x/1000000
        print(f"num_states_prefixtree = {(states_prefixtree)}")
        print(f"num_states_dfa = {(states_dfa)}")
        print(f"num_states_dfca = {(states_dfca)}")
        print(f"time_prefixtree = {n(time_prefixtree)}")
        print(f"time_dfa = {n(time_dfa)}")
        print(f"time_dfca = {n(time_dfca)}")
        # assert outputlocation
        # stats = {
        #     "num_states_prefixtree": states_prefixtree,
        #     "num_states_dfa": states_dfa,
        #     "num_states_dfca": states_dfca,
        # }
        # stats_to_csv(stats, Path(outputlocation), "num_states.csv")

    if states_dfca > states_dfa:
        dfa.visualize()
        dfcaMin.visualize()
        dfca.visualize()
        input("For the visualized DF(C)As, the minimal DFA is smaller than the corresponding \"minimal\" DFCA..")
    elif visualize:
        dfa.visualize()
        dfcaMin.visualize()
        dfca.visualize()
    return states_prefixtree, states_dfa, states_dfca

verbose = False
def main():
    from argparse import ArgumentParser, BooleanOptionalAction
    parser = ArgumentParser()
    subparsers = parser.add_subparsers(required=True)
    parser_random = subparsers.add_parser("randomized")
    parser_dir = subparsers.add_parser("from-directory")
    parser_arg = subparsers.add_parser("from-arg")
    parser_random.set_defaults(func=randomized)
    parser_dir.add_argument("directory", type=str)
    parser_dir.set_defaults(func=from_directory)
    parser_arg.add_argument("arg", nargs="*")
    parser_arg.set_defaults(func=from_args)
    parser.add_argument("-o", "--outputlocation", type=str)
    parser.add_argument("-g", "--graph-output", action=BooleanOptionalAction, default=False)
    parser.add_argument("-s", "--stats-output", action=BooleanOptionalAction, default=False)
    parser.add_argument("-v", "--visualize", action=BooleanOptionalAction, default=False)
    parser.add_argument("-V", "--verbose", action=BooleanOptionalAction, default=False)
    args = parser.parse_args()
    # TODO this (global variable) is not very elegant but maybe okay..
    global verbose
    verbose = args.verbose
    if not args.outputlocation and args.graph_output:
        print("if --graph_output is true, --outputlocation has to be specified")
        exit(1)
    # necessary_to_run = False
    # if args.graph_output:
    #     if not os.path.exists(os.path.join(args.outputlocation, "DFCA.dot")) or not os.path.exists(os.path.join(args.outputlocation, "DFA.dot")):
    #         necessary_to_run = True
    # if args.stats_output:
    #     if not os.path.exists(os.path.join(args.outputlocation, "num_states.csv")):
    #         necessary_to_run = True
    #     else:
    #         necessary_to_run = False
    # if necessary_to_run or (not args.graph_output and not args.stats_output):
    #     args.func(**vars(args))
    # else:
    #     print(f"skipping DF(C)A generation in directory {Path(args.outputlocation).absolute()} because the necessary files already exist")
    args.func(**vars(args))

if __name__ == "__main__":
    main()