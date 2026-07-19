"""LD5523 IC specification lookup table (from Excel IC SPEC sheet)."""

IC_SPEC = {
    "LD5523H1": {"switch_freq": 65, "uvlo_off": 8, "uvlo_on": 17.5, "vcc_ovp": 28, "vcs_limit": 0.5,
                 "fb_ovp": 3.5, "fb_uvp": 0.8, "fb_ibni": 95, "fb_ibno": 101, "vcs_otp": 0.5, "max_duty": 81},
    "LD5523E1": {"switch_freq": 65, "uvlo_off": 8, "uvlo_on": 17.5, "vcc_ovp": 28, "vcs_limit": 0.5,
                 "fb_ovp": 3.5, "fb_uvp": 0.8, "fb_ibni": 95, "fb_ibno": 101, "vcs_otp": 0.5, "max_duty": 81},
    "LD5523R":  {"switch_freq": 65, "uvlo_off": 8, "uvlo_on": 17.5, "vcc_ovp": 28, "vcs_limit": 0.5,
                 "fb_ovp": 3.5, "fb_uvp": 0.8, "fb_ibni": 95, "fb_ibno": 100, "vcs_otp": 0.5, "max_duty": 81},
    "LD5523H":  {"switch_freq": 65, "uvlo_off": 8, "uvlo_on": 17.5, "vcc_ovp": 28, "vcs_limit": 0.5,
                 "fb_ovp": 3.5, "fb_uvp": 0.8, "fb_ibni": 95, "fb_ibno": 100, "vcs_otp": 0.5, "max_duty": 81},
    "LD5523E":  {"switch_freq": 65, "uvlo_off": 8, "uvlo_on": 17.5, "vcc_ovp": 28, "vcs_limit": 0.5,
                 "fb_ovp": 3.5, "fb_uvp": 0.8, "fb_ibni": 95, "fb_ibno": 100, "vcs_otp": 0.5, "max_duty": 81},
    "LD5523D":  {"switch_freq": 65, "uvlo_off": 8, "uvlo_on": 17.5, "vcc_ovp": 28, "vcs_limit": 0.5,
                 "fb_ovp": 3.5, "fb_uvp": 0.8, "fb_ibni": 95, "fb_ibno": 100, "vcs_otp": 0.5, "max_duty": 81},
    "LD5523K":  {"switch_freq": 65, "uvlo_off": 8, "uvlo_on": 17.5, "vcc_ovp": 28, "vcs_limit": 0.5,
                 "fb_ovp": 3.5, "fb_uvp": 0.8, "fb_ibni": 95, "fb_ibno": 100, "vcs_otp": 0.5, "max_duty": 81},
    "LD5523N":  {"switch_freq": 65, "uvlo_off": 8, "uvlo_on": 17.5, "vcc_ovp": 28, "vcs_limit": 0.5,
                 "fb_ovp": 3.5, "fb_uvp": 0.8, "fb_ibni": 95, "fb_ibno": 90, "vcs_otp": 0.5, "max_duty": 81},
    "LD5523B":  {"switch_freq": 100, "uvlo_off": 8, "uvlo_on": 17.5, "vcc_ovp": 28, "vcs_limit": 0.5,
                 "fb_ovp": 3.5, "fb_uvp": 0.8, "fb_ibni": 95, "fb_ibno": 100, "vcs_otp": 0.5, "max_duty": 81},
    "LD5523C":  {"switch_freq": 100, "uvlo_off": 8, "uvlo_on": 17.5, "vcc_ovp": 28, "vcs_limit": 0.5,
                 "fb_ovp": 3.5, "fb_uvp": 0.8, "fb_ibni": 95, "fb_ibno": 100, "vcs_otp": 0.5, "max_duty": 81},
    "LD9535":   {"switch_freq": 65, "uvlo_off": 8, "uvlo_on": 17.5, "vcc_ovp": 28, "vcs_limit": 0.5,
                 "fb_ovp": 3.5, "fb_uvp": 0.8, "fb_ibni": 95, "fb_ibno": 105, "vcs_otp": 0.5, "max_duty": 81},
    "LD9534":   {"switch_freq": 65, "uvlo_off": 8, "uvlo_on": 17.5, "vcc_ovp": 28, "vcs_limit": 0.5,
                 "fb_ovp": 3.5, "fb_uvp": 0.8, "fb_ibni": 95, "fb_ibno": 105, "vcs_otp": 0.5, "max_duty": 81},
}

IC_TYPES = list(IC_SPEC.keys())
