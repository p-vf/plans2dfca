from revuz import DFA, State
from dfca import RandomLanguageGen
from typing import Collection
import sys
import traceback


class StreamDFA(DFA):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # mapping from signature to the respective state
        self.register: dict[tuple[bool, frozenset[tuple[int, State]]], State] = {}
        # this starts at 1 because the initial state is labelled with 0
        self.state_counter = 1

    def add_word(self, word: tuple[int, ...], debugstep = -1):
        curr_state_other_automaton = 0
        prev_state = None
        curr_state = self.initial
        for i in range(len(word) + 1):
            if len(curr_state.parents) > 1 or prev_state and len(curr_state.parents[prev_state]) > 1:
                assert prev_state is not None
                assert i > 0
                newstate = self.clone(curr_state)
                characters = curr_state.parents[prev_state]
                characters.remove(word[i - 1])
                if not characters:
                    del curr_state.parents[prev_state]
                if not curr_state.parents:
                    self.allstates.remove(curr_state)
                prev_state.update_succ(word[i-1], newstate)
                newstate.add_parent(prev_state, word[i-1])
                curr_state = newstate

            assert isinstance(curr_state.id, int)
            curr_state.id = (curr_state.id, curr_state_other_automaton)
            if i == len(word):
                break

            char = word[i]
            if char not in curr_state.succ:
                break
            prev_state = curr_state
            curr_state = curr_state.succ[char]
            curr_state_other_automaton += 1
            # print(f"added {char = }")

        if self.debug:
            self.visualize(f"incremental_{debugstep}_0_after_adding_prefix")

        prefix = word[:curr_state_other_automaton]
        suffix = word[curr_state_other_automaton:]
        # print("adding suffix:")
        for char in suffix:
            assert isinstance(self.sentinel.id, int)
            newstate = State((self.sentinel.id, curr_state_other_automaton), self.sentinel, False)
            self.allstates.add(newstate)
            curr_state.add_succ(char, newstate)
            newstate.add_parent(curr_state, char)
            curr_state = newstate
            curr_state_other_automaton += 1
            # print(f"added {char = }")

        self.finalstates.add(curr_state)

        if self.debug:
            self.visualize(f"incremental_{debugstep}_1_after_adding_suffix")

        # TODO remove this call to the inefficient revuz.
        self.revuz()
        if self.debug:
            self.visualize(f"incremental_{debugstep}_2_after_minimizing")

    def clone(self, state):
        newstate = State(state.id, state.sentinel, False, dict(state.succ))
        self.allstates.add(newstate)
        if state in self.finalstates:
            self.finalstates.add(newstate)
        for char in newstate.succ:
            child = newstate.succ[char]
            child.add_parent(newstate, char)
        return newstate

def validate_dfa(dfa: DFA):
    """checks if all states are reachable, all reachable states are in `dfa.allstates` and """
    not_visited = set(dfa.allstates)
    stack = [dfa.initial]
    while stack:
        curr_state = stack.pop()
        for parent in curr_state.parents:
            if parent not in dfa.allstates:
                print(f"parent {parent} of state {curr_state} not in allstates")
            assert parent in dfa.allstates
        if not curr_state in not_visited:
            continue
        for char in curr_state.succ:
            succ = curr_state.succ[char]
            if succ not in dfa.allstates:
                print(f"{succ = }")
            assert succ in dfa.allstates
            if succ in not_visited:
                stack.append(succ)
        not_visited.remove(curr_state)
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
        validate_dfa(dfa_b)
    except AssertionError:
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

def main():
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
        print(f"looking at language {lang}")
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
            if set(inc_lang) != set(dfa_b.decode()):
                print(f"resulting language from incremental dfa differs from correct langauge")
            inc_lang.append(w)
            if debug_lang:
                print(f"adding word {w}")
            try:
                dfa_b.add_word(w, i)
            except AssertionError:
                _, _, tb = sys.exc_info()
                traceback.print_tb(tb)
                tb_info = traceback.extract_tb(tb)
                filename, line, func, text = tb_info[-1]
                print(f"AssertionError: file: {filename}, line: {line}, function: {func}, text: {text}")

                c = charcount(inc_lang)
                if c < min_fail_language_charcount:
                    min_fail_language_charcount = c
                    min_fail_language = inc_lang
                break
        time_inc = time.perf_counter_ns() - time_inc
        print("incremental done")
        print(f"minimal failing language so far: {min_fail_language}")
        # compare the two DFAs, one made incrementally, the other from scratch
        time_ratio = time_inc / time_revuz
        max_time_ratio = max(time_ratio, max_time_ratio)
        if not is_same_lang(dfa_a, dfa_b) or not is_same(dfa_a, dfa_b):
            print(f"DFAs not same :(")
            input()
    print(f"revuz was at most {max_time_ratio} times faster than incremental")

if __name__ == "__main__":
    main()
