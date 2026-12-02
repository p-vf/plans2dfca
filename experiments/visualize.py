import networkx as nx
import argparse
from pyvis.network import Network
import shutil
import os
import sys
from pathlib import Path

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dot-file")
    args = parser.parse_args()
    dot_file = vars(args)["dot-file"]
    dot_file_path = Path(dot_file)
    if not os.path.exists(dot_file_path):
        print(f"ignoring dot-file {dot_file_path}: file does not exist")
        return
    # Confusingly, nt.write_html generates a superfluous folder called "./lib"
    # Therefore, we check if there is a folder with this name in this directory
    # already, as there could be strange interactions
    if os.path.exists("./lib"):
        print("Fatal error while visualizing: folder \"./lib\" already exists", file=sys.stderr)
        exit(1)
    g = nx.DiGraph(nx.nx_pydot.read_dot(dot_file))
    nodes = g.nodes()
    for node in nodes:
        # make initial node bigger
        if node == "0":
            nodes[node]["size"] = "75"
        # make final states red
        if nodes[node]["peripheries"] == "2":
            nodes[node]["color"] = "red"
    nt = Network(directed=True)
    nt.from_nx(g)
    nt.show_buttons()
    nt.write_html(str(dot_file_path.with_name(dot_file_path.name.split(".")[0] + ".html")))
    shutil.rmtree("./lib")

if __name__ == "__main__":
    main()
