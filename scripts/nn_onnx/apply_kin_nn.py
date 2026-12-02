#!/usr/bin/env python
"""
Apply the per-jet NN (kinfit_nn_training, exported to ONNX) to the
sf_ttdilep_kin arrays and write a 'kindisc' branch -- the NN alternative to
scripts/bdt_xgboost/apply_kin_bdt.py.

The output has exactly the format of the BDT output: a copy of the input tree
plus ``kindisc[n_events, n_slots]`` aligned with the jet slots of jetpt /
jetrank / flavour, remapped from [0, 1] to [-1, 1], NaN for empty slots and at
least KINDISC_MIN_WIDTH wide. All file handling (directory mode, shape
padding, chunked streaming) is reused from apply_kin_bdt.apply_bdt.

Inputs read per event (written by sf_ttdilep_kin for every array production):
    jetpt, jeteta, jetphi, jetmass   selected jets, leading pT first
    lep_pt, lep_eta, lep_phi, lep_mass   [n, 2], leading pT first
    met_pt, met_phi
    bdt_event_hash                   event number, for the train/test parity

Models: one or two ONNX files from kinfit_nn_training/export_onnx.py. The JSON
sidecar next to each model gives its training parity ("split") and says
whether the standardisation is part of the graph. With a split-0 and a split-1
model, every event is scored by the model trained on the other parity (as for
the BDT). With a single model all events are scored by it, including the MC
events it was trained on; a warning is printed.

A model exported without the standardisation (e.g. a plain torch.onnx.export)
needs ``--scaler scaler.json`` (``export_onnx.py --scaler-only``); without it
the script refuses to run, because raw inputs give meaningless scores.

Usage:
  python apply_kin_nn.py INPUT(.root|dir) OUTPUT.root --model model_split0.onnx [model_split1.onnx]
"""

import argparse
import json
import os
import sys

import numpy as np
import onnxruntime as ort

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bdt_xgboost"))
from apply_kin_bdt import DEFAULT_CHUNK_SIZE, apply_bdt  # noqa: E402

JET_BRANCHES = ["jetpt", "jeteta", "jetphi", "jetmass"]          # pt, eta, phi, mass
LEP_BRANCHES = ["lep_pt", "lep_eta", "lep_phi", "lep_mass"]
MET_BRANCHES = ["met_pt", "met_phi"]
REQUIRED = JET_BRANCHES + LEP_BRANCHES + MET_BRANCHES + ["bdt_event_hash", "jetrank"]
INPUT_NAMES = ["jets", "jet_mask", "leptons", "lep_mask", "met"]
DEFAULT_BATCH = 4096


class OnnxModel:
    """One exported model plus its metadata."""

    def __init__(self, path, scaler_path=None, threads=1):
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        so.inter_op_num_threads = threads
        self.path = path
        self.sess = ort.InferenceSession(path, sess_options=so, providers=["CPUExecutionProvider"])
        names = [i.name for i in self.sess.get_inputs()]
        if names != INPUT_NAMES:
            raise SystemExit(f"ERROR: {path}: inputs {names}, expected {INPUT_NAMES}")
        jets_in = self.sess.get_inputs()[0]
        self.max_jets = int(jets_in.shape[1])
        self.max_leptons = int(self.sess.get_inputs()[2].shape[1])
        # fixed batch size (old exports) or dynamic (export_onnx.py)
        b = jets_in.shape[0]
        self.fixed_batch = b if isinstance(b, int) else None

        side = os.path.splitext(path)[0] + ".json"
        self.meta = json.load(open(side)) if os.path.exists(side) else {}
        self.split = self.meta.get("split")
        self.scaler = None
        if scaler_path:
            raw = json.load(open(scaler_path))
            self.scaler = {k: (np.asarray(v["mean"], np.float32), np.asarray(v["std"], np.float32))
                           for k, v in raw.items()}
        elif not self.meta.get("includes_standardization", False):
            raise SystemExit(
                f"ERROR: {path} has no sidecar saying it includes the feature standardisation.\n"
                "  Re-export it with kinfit_nn_training/export_onnx.py, or pass --scaler JSON\n"
                "  (export_onnx.py CHECKPOINT OUT --scaler-only). Raw inputs give meaningless scores.")

    def logits(self, jets, jet_mask, leptons, lep_mask, met):
        if self.scaler is not None:
            jm, js = self.scaler["jets"]
            lm, ls = self.scaler["leptons"]
            mm, ms = self.scaler["met"]
            jets = ((jets - jm) / js * jet_mask[..., None]).astype(np.float32)
            leptons = ((leptons - lm) / ls * lep_mask[..., None]).astype(np.float32)
            met = ((met - mm) / ms).astype(np.float32)
        arrays = [jets, jet_mask, leptons, lep_mask, met]
        n = len(jets)
        bs = self.fixed_batch or DEFAULT_BATCH
        out = np.empty((n, self.max_jets), dtype=np.float32)
        for i in range(0, n, bs):
            k = min(bs, n - i)
            feed = {}
            for name, a in zip(INPUT_NAMES, arrays):
                part = a[i:i + k]
                if self.fixed_batch and k < bs:       # pad the last batch
                    pad = np.zeros((bs - k,) + a.shape[1:], dtype=a.dtype)
                    part = np.concatenate([part, pad])
                feed[name] = np.ascontiguousarray(part)
            out[i:i + k] = self.sess.run(None, feed)[0][:k]
        return out


def _jagged_to_padded(obj_arr, n_slots):
    """Object array of per-event 1-D arrays -> (values[n, n_slots], counts[n])."""
    counts = np.fromiter((len(x) for x in obj_arr), dtype=np.int64, count=len(obj_arr))
    out = np.zeros((len(obj_arr), n_slots), dtype=np.float32)
    if counts.sum() == 0:
        return out, counts
    flat = np.concatenate([np.asarray(x) for x in obj_arr]).astype(np.float32)
    ev = np.repeat(np.arange(len(obj_arr)), counts)
    slot = np.arange(len(flat)) - np.repeat(np.cumsum(counts) - counts, counts)
    keep = slot < n_slots
    out[ev[keep], slot[keep]] = flat[keep]
    return out, counts


def build_inputs(chunk, max_jets, max_leptons):
    """NN tensors from one chunk (library='np') of the sf_ttdilep_kin arrays."""
    cols, counts = [], None
    for b in JET_BRANCHES:
        vals, c = _jagged_to_padded(chunk[b], max_jets)
        cols.append(vals)
        counts = c if counts is None else counts
    jets = np.stack(cols, axis=-1)
    jet_mask = np.arange(max_jets)[None, :] < counts[:, None]
    leptons = np.stack([np.asarray(chunk[b], dtype=np.float32)[:, :max_leptons]
                        for b in LEP_BRANCHES], axis=-1)
    lep_mask = np.ones(leptons.shape[:2], dtype=bool)
    met = np.stack([np.asarray(chunk[b], dtype=np.float32) for b in MET_BRANCHES], axis=-1)
    return jets, jet_mask, leptons, lep_mask, met, counts


def make_score_fn(models):
    """score_fn for apply_bdt: probabilities on the jet slots of the chunk."""
    by_split = {m.split: m for m in models}
    cross = len(models) == 2

    def score(chunk):
        n_slots = chunk["jetrank"].shape[1]
        parity = np.asarray(chunk["bdt_event_hash"])[:, 0].astype(np.uint64) % 2
        kindisc = np.full((len(parity), n_slots), np.nan, dtype=np.float64)
        n_scored = 0
        groups = [(by_split[1 - p], parity == p) for p in (0, 1)] if cross \
            else [(models[0], np.ones(len(parity), dtype=bool))]
        for model, sel in groups:
            if not sel.any():
                continue
            sub = {b: chunk[b][sel] for b in REQUIRED}
            jets, jm, leps, lm, met, counts = build_inputs(sub, model.max_jets, model.max_leptons)
            prob = 1.0 / (1.0 + np.exp(-model.logits(jets, jm, leps, lm, met).astype(np.float64)))
            w = min(n_slots, model.max_jets)
            prob = np.where(jm[:, :w], prob[:, :w], np.nan)   # empty / truncated slots -> NaN
            out = np.full((len(prob), n_slots), np.nan)
            out[:, :w] = prob
            kindisc[sel] = out
            n_scored += int(jm[:, :w].sum())
        return kindisc, n_scored

    return score


def main():
    p = argparse.ArgumentParser(description="Apply the ONNX per-jet NN (adds kindisc branch).")
    p.add_argument("input", help="input ROOT file or directory of individual ROOT files")
    p.add_argument("output", help="output ROOT file")
    p.add_argument("--model", nargs="+", required=True,
                   help="one ONNX model, or the split-0 and split-1 models for cross-application")
    p.add_argument("--scaler", default=None,
                   help="standardisation JSON, only for models exported without it")
    p.add_argument("--chunk-size", type=int, default=DEFAULT_CHUNK_SIZE)
    p.add_argument("--threads", type=int, default=1, help="onnxruntime threads (default 1)")
    p.add_argument("--no-remap", dest="remap", action="store_false",
                   help="keep probabilities in [0,1] instead of 2p-1 in [-1,1]")
    args = p.parse_args()

    if len(args.model) > 2:
        p.error("--model takes one or two files")
    models = [OnnxModel(m, args.scaler, args.threads) for m in args.model]
    for m in models:
        std = "in graph" if m.scaler is None else f"from {args.scaler}"
        batch = f"fixed batch {m.fixed_batch}" if m.fixed_batch else "dynamic batch"
        print(f"Model {m.path}: split {m.split}, {m.max_jets} jet slots, {batch}, standardisation {std}")
    if len(models) == 2:
        if sorted([m.split for m in models]) != [0, 1]:
            raise SystemExit("ERROR: two models need training splits 0 and 1 (see their .json)")
        print("Cross-application: each event is scored by the model trained on the other parity")
    else:
        print("WARNING: single model -- all events are scored by it, including MC events of its "
              f"training parity (split {models[0].split}). Train and export the other parity for "
              "unbiased MC templates.")

    print(f"Applying NN to {args.input} ...")
    apply_bdt(args.input, args.output, models=None, chunk_size=args.chunk_size,
              remap=args.remap, score_fn=make_score_fn(models), required=REQUIRED)
    print("Done.")


if __name__ == "__main__":
    main()
