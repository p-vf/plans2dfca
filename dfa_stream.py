from revuz import DFA, State, StateSignature
from dfca import RandomLanguageGen
from typing import Collection, Literal, Any, Callable
import sys
import traceback

from inspect import currentframe
def linen():
    cf = currentframe()
    assert cf
    assert cf.f_back
    return cf.f_back.f_lineno

class StreamDFA(DFA):
    def __init__(self, update_callback: Callable[[State, bool], Any] |  None = None, update_granularity: Literal["0_word", "1_step", "2_state", "3_edge"] = "3_edge", **kwargs):
        super().__init__(**kwargs)
        # mapping from signature to the respective state
        self.register: dict[StateSignature, State] = {}
        # this starts at 1 because the initial state is labelled with 0
        self._state_counter = 100 # TODO fix this
        # TODO implement callback to this function
        no_update: Callable[[State, bool], Any] = lambda state, final: None
        self._update_callback = update_callback or no_update
        self.update_granularity = update_granularity

    @property
    def state_counter(self):
        self._state_counter += 1
        return self._state_counter

    def height(self, curr_idx, word):
        return len(word) - curr_idx

    def add_succ(self, state: State, char: int, succ: State):
        state.add_succ(char, succ)

    def update_succ(self, state: State, char: int, succ: State):
        state.update_succ(char, succ)

    def add_parent(self, state: State, parent: State, char: int):
        state.add_parent(parent, char)

    def make_final(self, state: State):
        self.finalstates.add(state)

    def add_word(self, word: tuple[int, ...], debugstep = -1):
        print(f"adding word: {word}")
        if self.debug:
            print(f"step {debugstep}: adding word {word}")
        if self.debug:
            self.visualize(f"incremental_{debugstep}_0_before_adding_word")
        curr_state = self.initial
        first_state: None | State = None
        curr_idx = 0
        first_state_idx = None
        visited_states = [curr_state]
        while curr_idx <= len(word):
            if len(curr_state.parents) > 1 or curr_idx > 0 and len(curr_state.parents[visited_states[curr_idx - 1]]) > 1:
                # curr_state is a confluence state!
                first_state = curr_state
                first_state_idx = curr_idx
                break
            if curr_idx == len(word) or word[curr_idx] not in curr_state.succ:
                break
            curr_state = curr_state.succ[word[curr_idx]]
            visited_states.append(curr_state)
            curr_idx += 1
            # print(f"added {char = }")

        if first_state:
            while curr_idx < len(word) and word[curr_idx] in curr_state.succ:
                curr_state = curr_state.succ[word[curr_idx]]
                visited_states.append(curr_state)
                curr_idx += 1
        last_state = curr_state
        # meaning of word[last_state_idx]: the character which would come right after the last state.
        # meaning of visited_states[last_state_idx]: last_state (not cloned)
        last_state_idx = curr_idx - 1
        yield linen()
        if first_state:
            last_state = self.clone(last_state)
            yield linen()
        else:
            first_state_idx = curr_idx - 1 # analogous to last_state_idx
        assert first_state_idx is not None

        suffix = word[curr_idx:]
        yield from self.add_suffix(last_state, suffix)

        if self.debug:
            self.visualize(f"incremental_{debugstep}_1_after_adding_suffix")

        if first_state:
            next_state = last_state
            for i in range(last_state_idx, first_state_idx - 2, -1):
                if i > first_state_idx - 1:
                    curr_state = self.clone(visited_states[i])
                    yield linen()
                else:
                    curr_state = visited_states[i]
                if word[i] in curr_state.succ:
                    curr_state.succ[word[i]].remove_parent(curr_state, word[i])
                    self.update_succ(curr_state, word[i], next_state)
                else:
                    self.add_succ(curr_state, word[i], next_state)
                # we don't have to care about removing parents from next_state,
                # because it is guaranteed to be a freshly cloned state which
                # means it has no parents.
                assert not next_state.parents
                self.add_parent(next_state, curr_state, word[i])
                next_state = curr_state

        if self.debug:
            self.visualize(f"incremental_{debugstep}_2_adding_cloned_states")
        validate_dfa(self)

        # TODO remove this call to the inefficient revuz.
        # self.revuz()
        # if self.debug:
        #     self.visualize(f"incremental_{debugstep}_3_after_minimizing")

    def add_suffix(self, state: State, suffix: tuple[int, ...]):
        if len(suffix) > 0:
            next_state = self.new_empty_state()
            self.make_final(next_state)
            self.allstates.add(next_state)
            yield linen()
            for char in reversed(suffix[1:]):
                curr_state = self.new_empty_state()
                self.allstates.add(curr_state)
                curr_state.add_succ(char, next_state)
                self.add_parent(next_state, curr_state, char)
                next_state = curr_state
                yield linen()
            self.add_succ(state, suffix[0], next_state)
            self.add_parent(next_state, state, suffix[0])
        else:
            self.make_final(state)

    def new_empty_state(self):
        new_state = State(self.state_counter, self.sentinel, False)
        self.allstates.add(new_state)
        return new_state

    def clone(self, state):
        newstate = self.new_empty_state()
        if self.debug:
            print(f"cloning state {state} resulted in: {newstate}")
        newstate.succ = dict(state.succ)
        self.allstates.add(newstate)
        if state in self.finalstates:
            self.make_final(newstate)
        for char in newstate.succ:
            child = newstate.succ[char]
            self.add_parent(child, newstate, char)
        return newstate

def validate_dfa(dfa: DFA):
    """checks if all states are reachable, all reachable states are in
    `dfa.allstates`, that the succ/parent relation makes sense, and other
    invariants that should hold across all well-defined dfas. If any of the
    invariants fail, an AssertionError is raised."""
    if isinstance(dfa, StreamDFA):
        for signature in dfa.register:
            actual_signature = dfa.to_signature(dfa.register[signature])
            if actual_signature != signature:
                print(f"entry {dfa.register[signature]} in register does not have the signature equal to it's key ({actual_signature})")
            assert actual_signature == signature
            if dfa.register[signature] not in dfa.allstates:
                print(f"entry {dfa.register[signature]} in register is not included in allstates")
            assert dfa.register[signature] in dfa.allstates
    not_visited = set(dfa.allstates)
    stack = [dfa.initial]
    while stack:
        curr_state = stack.pop()
        if not curr_state in not_visited:
            continue
        if curr_state.sentinel != dfa.sentinel:
            print(f"The sentinel state of state {curr_state} ({curr_state.sentinel}) does not match the one in the dfa ({dfa.sentinel})")
        for parent in curr_state.parents:
            if parent not in dfa.allstates:
                print(f"parent {parent} of state {curr_state} not in allstates")
            assert parent in dfa.allstates
            if not curr_state.parents[parent]:
                print(f"parent {parent} of state {curr_state} has empty set attached to it")
            for char in curr_state.parents[parent]:
                if char not in parent.succ:
                    print(f"parent {parent} of state {curr_state} has no successor on character {char}")
                assert char in parent.succ
                if parent.succ[char] != curr_state:
                    print(f"inconcistency in parent relation and succ of parent: {curr_state} has {parent} as parent with char {char}, but {parent} has no {curr_state} as successor")
                assert parent.succ[char] == curr_state
        for char in curr_state.succ:
            if curr_state not in curr_state.succ[char].parents:
                print(f"state {curr_state} has successor {curr_state.succ[char]} on char {char} but successor {curr_state.succ[char]} has no state {curr_state} as parent")
            assert curr_state in curr_state.succ[char].parents
            if char not in curr_state.succ[char].parents[curr_state]:
                print(f"state {curr_state} has successor {curr_state.succ[char]} on char {char} but successor {curr_state.succ[char]} has no such character with {curr_state} as parent")
            assert curr_state in curr_state.succ[char].parents
            succ = curr_state.succ[char]
            if succ not in dfa.allstates:
                print(f"{succ = }")
            assert succ in dfa.allstates
            if succ in not_visited:
                stack.append(succ)
        not_visited.remove(curr_state)
    if dfa.finalstates - dfa.allstates:
        print(f"There are some states in finalstates that are not in allstates")
    assert not dfa.finalstates - dfa.allstates
    if len(not_visited) == 1:
        assert dfa.sentinel in not_visited
        not_visited.remove(dfa.sentinel)
    if len(not_visited) > 0:
        print(f"{not_visited = }")
    assert len(not_visited) == 0

def is_sameish(dfa_a: DFA, dfa_b: DFA):
    """Checks if the two DFAs represent the same language, if they have the
    same number of states. If one of the DFAs is minimal, this is the same as
    checking if they are isomorphic."""
    return frozenset(dfa_a.decode()) == frozenset(dfa_b.decode()) and len(dfa_a.allstates) == len(dfa_b.allstates)

def is_same(dfa_a: DFA, dfa_b: DFA):
    """Returns True iff the two DFAs are the same (the identity function is an
    isomporphism b/w them) and if all the states are reachable."""
    visited = set()
    stack = [(dfa_a.initial, dfa_b.initial)]
    try:
        validate_dfa(dfa_a)
    except AssertionError:
        print_assertion_stacktrace()
        return False
    try:
        validate_dfa(dfa_b)
    except AssertionError:
        print_assertion_stacktrace()
        return False
    while stack:
        curr_state_a, curr_state_b = stack.pop()
        if curr_state_a.id != curr_state_b.id:
            return False
        for char in curr_state_a.succ:
            if char not in curr_state_b.succ:
                return False
            succ_a, succ_b = curr_state_a.succ[char], curr_state_b.succ[char]
            if succ_a in visited:
                continue
            stack.append((succ_a, succ_b))
            visited.add(succ_a)
        if len(curr_state_a.succ) != len(curr_state_b.succ):
            return False
    if dfa_a.sentinel.id != dfa_b.sentinel.id:
        return False
    return True

def print_assertion_stacktrace():
    _, _, tb = sys.exc_info()
    traceback.print_tb(tb)
    tb_info = traceback.extract_tb(tb)
    filename, line, func, text = tb_info[-1]
    print(f"AssertionError: file: {filename}, line: {line}, function: {func}, text: {text}")

def is_same_lang(dfa_a: DFA, dfa_b: DFA):
    lang_a = frozenset(dfa_a.decode())
    lang_b = frozenset(dfa_b.decode())
    if lang_a != lang_b:
        print(f"{lang_a = }\n{lang_b = }")
        return False
    return True

def charcount(lang: Collection[tuple[int, ...]]):
    count = 0
    for w in lang:
        count += len(w)
    return count

def first_main():
    import argparse
    from ast import literal_eval
    parser = argparse.ArgumentParser()
    parser.add_argument("-d", "--debug", type=str)
    args = parser.parse_args()
    debug_lang = literal_eval(args.debug) if args.debug else None

    import time
    import math
    import random
    langiter = RandomLanguageGen(0, 10, 50, 50, 2, 4, seed=42)
    random.seed(25)
    max_time_ratio = 0
    min_fail_language = None
    min_fail_language_charcount = math.inf
    iters = 1 if debug_lang else 50
    for _ in range(iters):
        lang = list(next(langiter))
        random.shuffle(lang)
        if debug_lang: lang = debug_lang
        print(f"==== looking at language {lang} ====")
        time_revuz = time.perf_counter_ns()
        dfa_b = StreamDFA(debug = bool(debug_lang))
        dfa_a = DFA()
        dfa_a.from_lang(lang)
        dfa_a.revuz()
        time_revuz = time.perf_counter_ns() - time_revuz
        print("revuz done")
        time_inc = time.perf_counter_ns()
        inc_lang = []
        for i, w in enumerate(lang):
            failed = False
            if set(inc_lang) != set(dfa_b.decode()):
                print(f"resulting language from incremental dfa differs from correct langauge")
                failed = True
            inc_lang.append(w)
            try:
                dfa_b.add_word(w, i)
            except AssertionError:
                print_assertion_stacktrace()
                failed = True

            if failed:
                c = charcount(inc_lang)
                if c < min_fail_language_charcount:
                    min_fail_language_charcount = c
                    min_fail_language = inc_lang
                break
        time_inc = time.perf_counter_ns() - time_inc
        print("incremental done")
        # compare the two DFAs, one made incrementally, the other from scratch
        time_ratio = time_inc / time_revuz
        max_time_ratio = max(time_ratio, max_time_ratio)
        dfa_b.visualize("dfa_b")
        dfa_a.visualize("dfa_a")
        if not is_same(dfa_a, dfa_b):
            print(f"DFAs not same :(")
            c = charcount(inc_lang)
            if c < min_fail_language_charcount:
                min_fail_language_charcount = c
                min_fail_language = inc_lang
        print(f"minimal failing language so far: {min_fail_language}")
            # input()
    print(f"revuz was at most {max_time_ratio} times faster than incremental")

def other_main():
    init_lang = {(1, 1, 1), (2, 2, 1)}
    w = (1, 2, 2, 2, 1)
    # init_lang = {(1, 2), (2, 2, 2)}
    # w = (1, 2, 2)
    stream_dfa = StreamDFA(debug = True)
    stream_dfa.from_lang(init_lang)
    stream_dfa.revuz()
    validate_dfa(stream_dfa)
    stream_dfa.add_word(w, 0)
    validate_dfa(stream_dfa)
    pass

main = first_main
if __name__ == "__main__":
    main()
