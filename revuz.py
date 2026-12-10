from graphviz import Digraph
from typing import cast
from pathlib import Path
from typing import Collection
from collections import defaultdict

# example from the paper revuz.pdf
input_words = {"aa", "aaa", "aaba", "aabbb", "abaa", "ababb", "abbab", "baa", "babb", "abaa", "bbbab", "caaad", "caac", "cbaad", "cbac", "ebb"}

# Source - https://stackoverflow.com/a/287944
# Posted by joeld, modified by community. See post 'Timeline' for change history
# Retrieved 2026-05-04, License - CC BY-SA 4.0

class bcolors:
    HEADER = '\033[95m'
    OKBLUE = '\033[94m'
    OKCYAN = '\033[96m'
    OKGREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'


# TODO change add_succ and update_succ to update the parent of the new successor accordingly
class State:
    def __init__(self, id: int, sentinel: "State | None", final: bool, successors: dict[int, "State"] | None = None):
        if successors is None:
            successors = {}
        self.succ = successors
        self.id = id
        # if sentinel is None, then final has to be false, because this state
        #   (self) is the sentinel state (which can never be final)
        assert not final or sentinel
        self.sentinel = sentinel if sentinel else self
        self.parents: dict["State", set[int]] = {} # TODO this should be a mapping from State to a (set of) character.
        # a height of -1 means the height of this state is undefined.
        # print(f"created state: {self}")

    def add_succ(self, char: int, succ: "State"):
        assert char not in self.succ
        self.succ[char] = succ

    def update_succ(self, char: int, succ: "State"):
        assert char in self.succ
        self.succ[char] = succ

    def add_parent(self, parent: "State", character: int):
        if parent in self.parents:
            self.parents[parent].add(character)
        else:
            self.parents[parent] = set([character])

    def remove_parent(self, parent: "State", character: int):
        self.parents[parent].remove(character)
        if not self.parents[parent]:
            del self.parents[parent]

    def next(self, char: int):
        return self.succ.get(char, self.sentinel)

    def __repr__(self):
        colors = ["\033[90m", "\033[92m", "\033[93m", "\033[94m", "\033[95m", "\033[96m"]
        bgcolors = ["\033[40m", "\033[42m", "\033[43m", "\033[44m", "\033[45m", "\033[46m"]
        h = hash(self)
        color_idx = h % len(colors)
        color = colors[color_idx]
        bgcolor_idx = h//len(colors) % (len(bgcolors) - 1)
        if bgcolor_idx >= color_idx:
            bgcolor_idx += 1
        bgcolor = bgcolors[bgcolor_idx]
        bold = bcolors.BOLD if h % 2 == 0 else ""
        underline = bcolors.UNDERLINE if h//2 % 2 == 0 else ""
        pre = color + bgcolor + bold + underline
        post = bcolors.ENDC
        return "State(" + str(self.id) + ", " + pre + str(h)[-4:] + post + ")"

        return "State(" + str(self.id) + ")"

    def __lt__(self, other):
        # source of this order: my buttocks
        # we just need this to introduce some determinism here
        assert isinstance(other, State)
        if isinstance(self.id, int):
            cmp_self = (self.id, self.id)
        else:
            cmp_self = self.id
        if isinstance(other.id, int):
            cmp_other = (other.id, other.id)
        else:
            cmp_other = other.id
        return cmp_self < cmp_other

# (final, height, ((symbol, successor), ...))
StateSignature = tuple[bool, int, tuple[tuple[int, State], ...]]

class DFA:
    def __init__(self, alphabet_labels: dict[int, str] | None = None, debug = False):
        self.debug = debug
        self.sentinel = State(-1, None, False)
        self.initial = State(0, self.sentinel, False)
        self.allstates = {self.sentinel, self.initial}
        self.finalstates: set["State"] = set()
        self.alphabet: list[int] = []
        self.alphabet_labels = alphabet_labels
        self.kind = "DFA"
        self.state_to_height: defaultdict[State, int] = defaultdict(lambda: -1)

    def from_lang(self, language: Collection[tuple[int, ...]]):
        """generates the prefix-tree of a given language"""
        language = cast(set[tuple[int, ...]], language)
        for w in language:
            curr = self.initial
            for i in range(len(w)):
                assert curr != self.sentinel
                if w[i] not in self.alphabet:
                    self.alphabet.append(w[i])
                if curr.next(w[i]) == self.sentinel:
                    newstate = State(len(self.allstates) - 1, self.sentinel, False)
                    self.allstates.add(newstate)
                    curr.add_succ(w[i], newstate)
                    newstate.add_parent(curr, w[i])
                else:
                    # nothing has to be done here, because there already
                    # exists such a state
                    pass
                curr = curr.next(w[i])
                assert len(self.sentinel.succ) == 0
            assert curr != self.sentinel
            self.finalstates.add(curr)
        if not language:
            self.allstates.remove(self.initial)
            self.initial = self.sentinel
        self.sentinel.id = len(self.allstates) - 1

    def get_partition(self):
        # NOTE: this function does not terminate if there is a cycle in the dfa
        maxheight = -1
        height = 0
        next_states = set(self.finalstates)
        while next_states:
            curr_states = next_states
            next_states = set()
            while curr_states:
                state = curr_states.pop()
                self.state_to_height[state] = max(self.state_to_height[state], height)
                maxheight = max(self.state_to_height[state], maxheight)
                for parent in state.parents:
                    next_states.add(parent)
            height += 1

        partition = [set() for _ in range(maxheight + 1)]
        for s in self.allstates:
            if self.state_to_height[s] >= 0:
                partition[self.state_to_height[s]].add(s)
        return partition

    def to_label(self, state: State):
        if self.debug:
            # append hash so that states with the same label are different nodes in the graph
            height = self.state_to_height[state] if state in self.state_to_height else None
            return f"{str(state.id)},{str(abs(hash(state)))[-4:]}({height})"
        return str(state.id)

    def to_graph_heights(self):
        dot = Digraph(graph_attr={"rankdir":"TB"})
        subgraphs = []
        for i in range(max(self.state_to_height[self.initial], 0) + 1):
            di = Digraph(name="" + str(i))
            di.attr(rank="same")
            subgraphs.append(di)
        for state in self.allstates: #.union(illegal_states):
            iden = self.to_label(state)
            peripheries = "2" if state in self.finalstates else "1"
            if state in self.state_to_height and self.state_to_height[state] >= 0:
                subgraphs[self.state_to_height[state]].node(iden, iden, peripheries = peripheries)
            else:
                if state != self.sentinel:
                    print(f"creation of graph: ommitted non-sentinel state {state} because it has no height")
            # dot.node(iden, iden, peripheries=peripheries)
        for subgraph in subgraphs:
            dot.subgraph(subgraph)
        for state in self.allstates:
            iden = self.to_label(state)
            mapping: dict[State, set[int]] = {}
            for char in state.succ:
                succ = state.next(char)
                if succ in mapping:
                    mapping[succ].add(char)
                else:
                    mapping[succ] = set([char])
            if state not in self.state_to_height:
                if state != self.sentinel:
                    print(f"creation of graph: ommitted non-sentinel state {state} because it has no height")
            else:
                for succ in mapping:
                    dot.edge(self.to_label(state), self.to_label(succ), group_str(mapping[succ], self.alphabet_labels), _attributes={"decorate":"True", "labelfloat":"True"})
        return dot

    def to_graph(self):
        dot = Digraph()
        for state in self.allstates: #.union(illegal_states):
            iden = self.to_label(state)
            peripheries = "2" if state in self.finalstates else "1"
            dot.node(iden, iden, peripheries=peripheries)
        for state in self.allstates:
            iden = self.to_label(state)
            mapping: dict[State, set[int]] = {}
            for char in state.succ:
                succ = state.next(char)
                if succ in mapping:
                    mapping[succ].add(char)
                else:
                    mapping[succ] = set([char])
            for succ in mapping:
                dot.edge(self.to_label(state), self.to_label(succ), group_str(mapping[succ], self.alphabet_labels), _attributes={"decorate":"True", "labelfloat":"True"})
        return dot

    def visualize(self, name: str | None = None, directory: str = "graphs", view = False):
        if name is None:
            name = self.kind
        dot = self.to_graph()
        dot.name = name
        dot.directory = directory
        dot.engine = "fdp"
        dot.graph_attr["maxiter"] = "100"
        dot.render(view=view, filename=name)

    def to_dot_file(self, directory: Path):
        """Saves DFCA as a graphviz file to directory `directory` with name `{self.kind}.dot`"""
        directory.mkdir(parents=True, exist_ok=True)
        filename = self.kind + ".dot"
        print(f"saving {self.kind} to dot-file \"{(directory/filename).absolute()}\"")
        dot = self.to_graph()
        dot.save(filename=filename, directory=directory)

    def decode(self) -> set[tuple[int, ...]]:
        # NOTE: if there is a cycle in the dfa, this function does not terminate
        stack: list[tuple[State, tuple[int, ...]]] = [(self.initial, ())]
        res: set[tuple[int, ...]] = set()

        while stack:
            state, prefix = stack.pop()
            if state in self.finalstates:
                res.add(prefix)
            for char in state.succ:
                stack.append((state.succ[char], prefix + (char,)))
        return res

    def to_signature(self, state: State) -> StateSignature:
        return (state in self.finalstates, self.state_to_height[state], tuple((character, state.succ[character]) for character in sorted(state.succ)))

    def sort_states(self, states: list[State]) -> list[tuple[StateSignature, State]]:
        signaturelist = [self.to_signature(state) for state in states]
        sorted_signature_state_tuples = sorted(zip(signaturelist, states), key = lambda t: t[0])
        return sorted_signature_state_tuples

    def merge(self, a: State, b: State):
        """merges state b into state a"""
        for k in b.succ:
            succ = b.succ[k]
            if b in succ.parents:
                del succ.parents[b]
            succ.add_parent(a, k)
        for parent in b.parents:
            for char in b.parents[parent]:
                parent.update_succ(char, a)
        self.finalstates.discard(b)
        self.allstates.remove(b)

    def revuz(self):
        p = self.get_partition()
        for h, block in enumerate(map(sorted, p)):
            if h == 0:
                s = block[0]
                for other in block[1:]:
                    self.merge(s, other)
            else:
                sorted_states_sign = self.sort_states(block)
                prev_sign, prev_state = sorted_states_sign[0]
                for n in sorted_states_sign[1:]:
                    if prev_sign == n[0]:
                        self.merge(prev_state, n[1])
                    else:
                        prev_sign, prev_state = n

        # NOTE: use normalize instead of relabel_tuplestates if you want an ordered automaton (i.e. when using the output to create a minimal DFCA)
        self.normalize()
        # self.relabel_tuplestates()

    def normalize(self):
        """renames the labels so that the automaton is ordered and the automaton
        is normalized according to the order of the alphabet."""
        # we order the labels of the states by minimal depth, and give
        # the labelnames deterministically, according to the order of
        # the alphabet. we do this with a breadth-first traversal
        state_depth = {}
        depth = 0
        next_states = [self.initial]
        while next_states:
            curr_states = next_states
            next_states: list[State] = []
            while curr_states:
                state = curr_states.pop()
                # add itself as parent to the children
                for char in state.succ:
                    state.succ[char].add_parent(state, char)
                if state in state_depth:
                    continue
                state_depth[state] = depth
                for char in sorted(state.succ):
                    next_states.append(state.succ[char])
            depth += 1
        max_depth = depth - 1

        states_by_depth = [[] for _ in range(max_depth + 1)]
        for state in state_depth:
            assert state not in states_by_depth[state_depth[state]]
            states_by_depth[state_depth[state]].append(state)

        iter = 0
        for stateset in states_by_depth:
            for state in stateset:
                if self.debug and state.id != iter:
                    print(f"state {state.id} is renamed to {iter}")
                state.id = iter
                iter += 1
        self.sentinel.id = len(self.allstates) - 1

    def relabel_tuplestates(self):
        """renames the labels so that the automaton does not contain tuples as
        labels. This method should not be necessary in the future (we should not
        use tuples as labels to begin with)."""
        # we order the labels of the states by minimal depth, and give
        # the labelnames deterministically, according to the order of
        # the alphabet. we do this with a breadth-first traversal
        # TODO if we keep this, this has to be optimized. (states don't have
        # to be sorted according to their depth for this kind of relabelling)
        max_label = 0
        state_depth = {}
        depth = 0
        next_states = [self.initial]
        while next_states:
            curr_states = next_states
            next_states: list[State] = []
            while curr_states:
                state = curr_states.pop()
                if isinstance(state.id, int):
                    max_label = max(state.id, max_label)
                # add itself as parent to the children
                for char in state.succ:
                    state.succ[char].add_parent(state, char)
                if state in state_depth:
                    continue
                state_depth[state] = depth
                for char in sorted(state.succ):
                    next_states.append(state.succ[char])
            depth += 1
        max_depth = depth - 1

        states_by_depth = [[] for _ in range(max_depth + 1)]
        for state in state_depth:
            assert state not in states_by_depth[state_depth[state]]
            states_by_depth[state_depth[state]].append(state)

        iter = max_label + 1
        for stateset in states_by_depth:
            for state in stateset:
                if state.id == (0,0):
                    state.id = 0
                    continue
                if state.id != iter and isinstance(state.id, tuple):
                    if self.debug:
                        print(f"state {state.id} is renamed to {iter}")
                    state.id = iter
                    iter += 1
        self.sentinel.id = iter

def group_str(chars: set[int], labels: dict[int, str] | None = None) -> str:
    num_iter = iter(sorted(chars))
    if not labels:
        start = next(num_iter)
        ranges: list[tuple[int, int]]= [(start, start)]
        for i in num_iter:
            if i != ranges[-1][1] + 1:
                ranges.append((i,i))
            else:
                ranges[-1] = (ranges[-1][0], i)
        res = ""
        for i in range(len(ranges)):
            (s, e) = ranges[i]
            if s == e:
                res += str(s)
            elif s == e - 1:
                res += str(s) + "," + str(e)
            else:
                res += str(s) + ".." + str(e)
            res += "," if i < len(ranges) else ""
        return res
    else:
        return ",".join([labels[i] for i in sorted(chars)])

def main():
    dfa = DFA()
    print(f"input words: {input_words}")
    language = {tuple(map(lambda x: ord(x), w)) for w in input_words}
    dfa.from_lang(language)
    dfa.revuz()
    P = dfa.get_partition()
    dfa.sort_states(list(dfa.allstates))
    for i, p in enumerate(P):
        print(f"p_{i} = {p}")
    if frozenset(dfa.decode()) == frozenset(language):
        print("Generated DFA accepts the same set of words as was input :)")
    else:
        print("Generated DFA does not accept the same set of words as was input :(")

    import random
    error = False
    alphabet = [1, 2, 3, 4]
    num_states_prev = 0
    num_states_after = 0
    for i in range(200):
        language = set()
        for _ in range(i):
            word = ()
            for _ in range(random.randint(0, 20)):
                word += (alphabet[random.randint(0, len(alphabet)-1)],)
            language.add(word)
        d = DFA()
        d.from_lang(language)
        num_states_prev += len(d.allstates)
        prev_result = frozenset(d.decode())
        d.revuz()
        num_states_after += len(d.allstates)
        after_result = frozenset(d.decode())
        if not(after_result == frozenset(language) == prev_result):
            print(f"randomly generated language {language} does not result in the same language..")
            error = True
    if error:
        print("There is a mistake in the implementation :(")
    else:
        print("No mistake in implementation detected :)")
    print(f"States...\n...before revuz: {num_states_prev}\n...after revuz: {num_states_after}")


if __name__ == "__main__":
    main()