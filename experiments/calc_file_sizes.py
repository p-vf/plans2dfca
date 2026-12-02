import argparse
import os

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory")
    parser.add_argument("zip-file")
    args = parser.parse_args()
    zip_file = vars(args)["zip-file"]
    directory = vars(args)["directory"]
    with open("num_states.csv", "a+") as f:
        zipped_plans_size = os.stat(zip_file).st_size
        unzipped_plans_size = 0
        num_plans = 0
        for p in os.listdir(directory):
            plan_path = os.path.join(directory, p)
            # print(f"{plan_path = }")
            num_plans += 1
            plan_size = os.stat(plan_path).st_size
            # print(f"{plan_size = }")
            unzipped_plans_size += plan_size
        f.write(f"zipped_plans_size,{zipped_plans_size}\n")
        f.write(f"unzipped_plans_size,{unzipped_plans_size}\n")
        f.write(f"num_plans,{num_plans}\n")

if __name__ == "__main__":
    main()
