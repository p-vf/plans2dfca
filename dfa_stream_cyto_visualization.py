from dash import Dash, html, Input, Output, State as _State, callback
from dash.exceptions import PreventUpdate
import dash_cytoscape as cyto
from dfa_stream import StreamDFA
from revuz import State
from pprint import pprint
from itertools import repeat, chain

cyto.load_extra_layouts()

layouts = [{'name': 'dagre', "animate": True, 'animationDuration': 1500}, {'name': 'cola'}, {'name':'preset'}]
layout_iter = chain.from_iterable(repeat(layouts))

DataDict = dict[str, 'DataDict | str']

# TODO clean up global variables!
dfa = StreamDFA()
dfa.from_lang({(1, 2, 2), (2, 2, 2, 2)})
dfa.revuz()

app = Dash()

edges = []
nodes = []

def transition_to_edge(state, char) -> DataDict:
    return {"data":{"source": str(state.id), "target": str(state.succ[char].id), "label": str(char)}}

def state_to_node(state) -> DataDict:
    d: DataDict = {"data":{"id": str(state.id)}}
    if state in dfa.finalstates:
        d.update({"classes": "final"})
    return d

def update_visualization():
    global nodes, edges
    nodes = []
    nodes = [state_to_node(state) for state in dfa.allstates]

    edges = [
        transition_to_edge(state, char)
        for state in dfa.allstates for char in state.succ
    ]

stylesheet = [
    {
        'selector': 'node',
        'style': {
            'background-color': '#BFD7B5',
            'label': 'data(id)',
        }
    },
    {
        'selector': 'edge',
        'style': {
            'curve-style': 'bezier',
            'target-arrow-shape': 'triangle',
            'line-color': '#A3C4BC',
            'label': 'data(label)',
        }
    },
    {
        'selector': '.final',
        'style': {
            'background-color': '#FF0000'
        }
    },
]

update_visualization()
app.layout = html.Div([
    html.Div([
        html.Button('Switch layout', id='btn-switch-layout', n_clicks_timestamp=0),
        html.Button('Next Step', id='btn-next-step', n_clicks_timestamp=0),
    ]),
    cyto.Cytoscape(
        id='cytoscape-elements-callbacks',
        layout=next(layout_iter),
        stylesheet=stylesheet,
        style={'width': '100%', 'height': '1000px'},
        elements=edges+nodes
    )
])

def print_visualization_state():
    print("==== edges ====")
    pprint(edges)
    print("==== nodes ====")
    pprint(nodes)
    print("====       ====")

def check_visualization(dfa):
    edges_copy = list(edges)
    edges_to_remove = []
    for state in dfa.allstates:
        for char in state.succ:
            edge = transition_to_edge(state, char)
            try:
                i = edges_copy.index(edge)
                edges_to_remove.append(i)
            except ValueError:
                print(f"no edge found in visualization for edge ({state}, {char}, {state.succ[char]})")
                print("==== edge  ====")
                pprint(edge)
                print_visualization_state()
                assert False
    for i in reversed(sorted(edges_to_remove)):
        edges_copy[i], edges_copy[-1] = edges_copy[-1], edges_copy[i]
        edges_copy.pop()
    if len(edges_copy) > 0:
        print(f"There are edges in the visualization that aren't in the dfa: {edges_copy}")
        assert False

    nodes_copy = list(nodes)
    nodes_to_remove = []
    for state in dfa.allstates:
        node = state_to_node(state)
        try:
            i = nodes_copy.index(node)
            nodes_to_remove.append(i)
        except ValueError:
            print(f"no node found in visualization for state {state}")
            print("==== node  ====")
            pprint(node)
            print_visualization_state()
    for i in reversed(sorted(nodes_to_remove)):
        nodes_copy[i], nodes_copy[-1] = nodes_copy[-1], nodes_copy[i]
        nodes_copy.pop()
    if len(edges_copy) > 0:
        print(f"There are nodes in the visualization that aren't states in the dfa: {nodes_copy}")
        assert False

@callback(Output('cytoscape-elements-callbacks', 'layout'),
              Input('btn-switch-layout', 'n_clicks'),
              _State('cytoscape-elements-callbacks', 'layout'))
def update_elements(n_clicks, layout):
    if n_clicks is None:
        raise PreventUpdate
    print(f"updating layout {layout} to ", end="")
    layout = next(layout_iter)
    print(f"{layout}")
    return layout

vals = None
@callback(Output('cytoscape-elements-callbacks', 'elements'), Input('btn-next-step', 'n_clicks'))
def next_step(n_clicks):
    if n_clicks is None:
        raise PreventUpdate
    global vals
    print("doing next step")
    if vals is None:
        vals = dfa.add_word((1, 2, 2, 2))
    try:
        line = next(vals)
        print(f"stopped at line: {line}")
    except StopIteration:
        print("end of adding word!")
    update_visualization()
    check_visualization(dfa)
    return nodes + edges

if __name__ == '__main__':
    app.run(debug=True)

