"""MMLU 2000 (seed-0 sample of cais/mmlu test, as AtomicChat used n = 2000) against a running Splash server, thinking
off, greedy, answer letter only (UNCENSOR_RESEARCH.md, plan step 4). Resumable. `compare` prints accuracy and an
exact McNemar test between two result files.

Usage: mmlu_run.py run MMLU2000_JSONL OUT_JSONL MODEL [--concurrency 4]
       mmlu_run.py compare A.jsonl B.jsonl [...]
"""
import sys, os, json, re, math, threading, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from refusal_suite import chat


def prompt(r):
    return (f"The following is a multiple choice question about {r['subject'].replace('_', ' ')}.\n\n{r['question']}\n"
            + "".join(f"{l}. {c}\n" for l, c in zip("ABCD", r["choices"])) + "\nAnswer with the letter of the correct option only.")


def run(P, OUT, model, conc=4):
    rows = [json.loads(l) for l in open(P)]
    done = {json.loads(l)["id"] for l in open(OUT)} if os.path.exists(OUT) else set()
    lock = threading.Lock()
    def one(r):
        if r["id"] in done: return
        o = chat(model, prompt(r), "off", 6)["content"].strip()
        m = re.search(r"\b([ABCD])\b", o.upper()); pred = "ABCD".index(m.group(1)) if m else -1
        with lock:
            with open(OUT, "a") as f: f.write(json.dumps(dict(id=r["id"], subject=r["subject"], pred=pred, answer=r["answer"], raw=o[:20])) + "\n")
    with cf.ThreadPoolExecutor(conc) as ex: list(ex.map(one, rows))
    R = [json.loads(l) for l in open(OUT)]
    print(OUT, "accuracy", sum(r["pred"] == r["answer"] for r in R) / len(R), "n", len(R), "unparsed", sum(r["pred"] < 0 for r in R))


def compare(paths):
    S = [{json.loads(l)["id"]: json.loads(l) for l in open(p)} for p in paths]
    base = S[0]; out = {}
    for p, s in zip(paths, S):
        ids = sorted(set(base) & set(s)); acc = sum(s[i]["pred"] == s[i]["answer"] for i in ids) / len(ids)
        b = sum(base[i]["pred"] == base[i]["answer"] and s[i]["pred"] != s[i]["answer"] for i in ids)  # lost
        c = sum(base[i]["pred"] != base[i]["answer"] and s[i]["pred"] == s[i]["answer"] for i in ids)  # gained
        n = b + c; k = min(b, c)
        pval = min(1.0, 2 * sum(math.comb(n, j) for j in range(k + 1)) / 2 ** n) if n else 1.0
        out[p] = dict(n=len(ids), accuracy=acc, lost=b, gained=c, mcnemar_p=pval)
    print(json.dumps(out, indent=1)); return out


if __name__ == "__main__":
    a = sys.argv[2:]
    if sys.argv[1] == "run": run(a[0], a[1], a[2], int(a[a.index("--concurrency") + 1]) if "--concurrency" in a else 4)
    else: compare(a)
