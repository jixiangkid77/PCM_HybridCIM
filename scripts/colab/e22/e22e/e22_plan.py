"""Frozen run plan of E22 (protocol v2, section 5). Every condition has an id, the drift model,
the system setting, the defect parameters, the seeds, the arms and the read times. The seeds start
at 100: none of them was used while the code was being written and tested."""

TIMES = [1.0, 1e3, 1e5, 1e6, 3e7]
SENS_TIMES = [1.0, 1e3, 1e6]
BASE = {"p": 1e-3, "k": 1.0, "se": 0.05, "b": "6"}

ARMS_M1 = ["nofault", "none", "reenc:x", "reenc:b6", "reda:x", "reda_w:x", "pair", "pair_r:x",
           "scheme:x", "scheme:b6", "fb16:b6", "fball:b6", "pair_eb"]
PAIR_REFS = ["pair", "pair_ufa", "pair_gdc", "pair_gfa", "pair_tot", "pair_tfa", "pair_pp", "pair_med", "pair_rc"]
ARMS_CL = (["nofault", "none", "reenc:x", "reenc:b6", "reda:x", "reda_w:x", "reda_fa:x"] + PAIR_REFS +
           ["pair_r:x", "pair_rf:x", "scheme:x", "scheme:b6", "scheme_std:b6", "fb16:b6", "fball:b6", "pair_eb"])
SENS_ARMS = ["nofault", "reenc:x", "reda_w:x", "pair", "pair_r:x", "pair_ufa", "pair_gdc", "pair_gfa",
             "pair_med", "pair_rc", "scheme:b6", "fball:b6"]
ADC_ARMS = {"M1": ["nofault", "none", "reenc:x", "reda_w:x", "pair_r:x", "scheme:b6", "fball:b6"],
            "M2": ["nofault", "none", "reenc:x", "reda_w:x", "pair", "pair_r:x", "pair_rf:x", "pair_ufa", "scheme:b6",
                   "fball:b6"]}

SETTINGS = {                       # write noise, protection
    "P2": ("p2", "P2"),            # LeNet-5 of P2: P2's noise model and mask A
    "RA": ("none", None),          # ResNet-50, defects only
    "RB": ("p2", "LA50"),          # ResNet-50, P2's noise model and layer-aware protection at beta = 50 %
}


def _c(cid, setting, model, s, seeds, arms, times=TIMES, **kw):
    c = dict(BASE)
    c.update(id=cid, setting=setting, model=model, s=s, seeds=list(seeds), arms=list(arms), times=list(times))
    c.update(kw)
    return c


def _sens(prefix, setting, seeds, p_hi):
    out = []
    T = SENS_TIMES
    for tag, s in (("O1", 0.1), ("O2", 0.5)):
        for p in (1e-4, p_hi):
            out.append(_c(f"{prefix}-{tag}-p{p:g}", setting, "M2", s, seeds, SENS_ARMS, T, p=p))
        for k in (1.5, 2.0, 3.0):
            out.append(_c(f"{prefix}-{tag}-k{k:g}", setting, "M2", s, seeds, SENS_ARMS, T, k=k))
        for k in (1.5, 2.0):          # stuck cell more conductive than a full-SET partner
            out.append(_c(f"{prefix}-{tag}-ks{k:g}kp1", setting, "M2", s, seeds, SENS_ARMS, T, k=k, kp=1.0))
        for se in (0.1, 0.2, 0.5):
            out.append(_c(f"{prefix}-{tag}-se{se:g}", setting, "M2", s, seeds, SENS_ARMS, T, se=se))
        for b in ("4", "8"):
            out.append(_c(f"{prefix}-{tag}-b{b}", setting, "M2", s, seeds,
                          ["nofault", f"reenc:b{b}", f"pair_r:b{b}", f"scheme:b{b}", f"fball:b{b}"], T, b=b))
        out.append(_c(f"{prefix}-{tag}-M3", setting, "M3", s, seeds, SENS_ARMS, T))
    for s in (0.0, 0.01):
        out.append(_c(f"{prefix}-O1-s{s:g}", setting, "M2", s, seeds, SENS_ARMS, T))
    return out


# E22d (registered on 2026-12-01, before any E22 result was seen): the crystalline phase of IBM's doped GST
# drifts with nu ~ 0.028 (Sarwat et al. 2021, Adv. Funct. Mater. 31, 2106547, doi:10.1002/adfm.202106547),
# the platform behind M2; the primary cells use 0.005 (undoped GST, TSMC-type doped GST, Ge-rich GST at room
# temperature). The E22d cells repeat M2 primary cells of ResNet-50 with nu_x ~ N(0.028, 0.002) for the
# stuck-SET cells and the SET partners (the drift-aware offsets use the same mean). Reduced on 2026-12-02,
# after G1 (O2 partial through the tot reference only, H: fallback not needed) and before any E22d result:
# the ResNet cells RA1x, RA2x, RB2x with the four arms of the O1 rule plus none and pair. RA1x decides the
# registered consequence, RB2x supports it, RA2x is reported. RB3x was added at the same time as a
# descriptive cell outside the registration; it runs last and does not enter the conclusion.
NUX_DGST = 0.028
ARMS_NUX = ["nofault", "none", "reenc:x", "reda_w:x", "pair", "pair_r:x"]

S10 = range(100, 110)
S5 = range(100, 105)
S3 = range(100, 103)

# LeNet-5 (E22a): the P2 system (mask A, P2's write noise, 5-bit ADC readout), 10,000 MNIST test images
LENET = {
    "primary": [_c("L1", "P2", "M1", 0.1, S10, ARMS_M1),
                _c("L2", "P2", "M2", 0.1, S10, ARMS_CL),
                _c("L3", "P2", "M2", 0.5, S10, ARMS_CL)],
    "sens": _sens("Ls", "P2", S5, 5e-3),
}

# ResNet-50 (E22b ideal readout, E22c bit-level ADC): RA = defects only; RB = the P2 system
RESNET = {
    "primary": [_c("RA1", "RA", "M2", 0.1, S5, ARMS_CL),
                _c("RA2", "RA", "M2", 0.5, S5, ARMS_CL),
                _c("RB1", "RB", "M1", 0.1, S5, ARMS_M1),
                _c("RB2", "RB", "M2", 0.1, S5, ARMS_CL),
                _c("RB3", "RB", "M2", 0.5, S5, ARMS_CL)],
    "sens": _sens("RAs", "RA", S3, 1e-2),
    "adc": [_c("RB3-adc", "RB", "M2", 0.5, S3, ADC_ARMS["M2"], times=[1.0, 1e6]),     # first: the closed loop
            _c("RB1-adc", "RB", "M1", 0.1, S3, ADC_ARMS["M1"], times=[1.0, 1e6])],
    "nux": [_c("RA1x", "RA", "M2", 0.1, S5, ARMS_NUX, nux=NUX_DGST),
            _c("RA2x", "RA", "M2", 0.5, S5, ARMS_NUX, nux=NUX_DGST),
            _c("RB2x", "RB", "M2", 0.1, S5, ARMS_NUX, nux=NUX_DGST),
            _c("RB3x", "RB", "M2", 0.5, S5, ARMS_NUX, nux=NUX_DGST)],      # descriptive, outside the registration
}

# E22e (P2 v8.4, protocol v2.0, Run 3, registered on 2026-12-04 before any E22e result): the layer-aware cells of
# E22b and E22d with every layer keeping its array (READ_ALL), as the fixed crossbar of Sections III-B and V-G does.
# The ids end in "e"; the seeds, draws and arms are those of the original cells, so that nofault must reproduce them.
ARMS_E = ["nofault", "none", "reenc:x", "reda_w:x", "pair_r:x"]
RESNET["readall"] = [_c("RB2e", "RB", "M2", 0.1, S5, ARMS_E, readall=True),
                     _c("RB2xe", "RB", "M2", 0.1, S5, ARMS_E, nux=NUX_DGST, readall=True),
                     _c("RB1e", "RB", "M1", 0.1, S5, ARMS_E, readall=True),     # all five times (Fig. 12(b))
                     _c("RB3e", "RB", "M2", 0.5, S5, ARMS_E, times=[1.0, 1e6], readall=True),
                     _c("RB3xe", "RB", "M2", 0.5, S5, ARMS_E, times=[1.0, 1e6], nux=NUX_DGST, readall=True)]

MODEL_OF = {c["id"]: c["model"] for parts in (LENET, RESNET) for plan in parts.values() for c in plan}


def setting_flags(setting):
    """(write noise, protection) of a system setting."""
    return SETTINGS[setting]


def count(plan):
    return sum(len(c["seeds"]) * len(c["arms"]) * len(c["times"]) for c in plan)


if __name__ == "__main__":
    for name, parts in (("LeNet", LENET), ("ResNet", RESNET)):
        for part, plan in parts.items():
            print(f"{name:7s} {part:8s} conditions {len(plan):3d}  evaluations {count(plan):6d}")
