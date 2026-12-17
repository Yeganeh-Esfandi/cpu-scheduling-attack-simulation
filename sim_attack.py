# -*- coding: utf-8 -*-
"""
شبیه‌سازی سادهٔ «حملهٔ خصمانه به پردازنده»
ستون ۱: زمان‌بند هوشمند که سهم CPU هر برنامه را از ویژگی‌های رفتاری تخمین می‌زند
        و برنامهٔ بدون استفاده را موقتاً می‌بندد.
ستون ۲: برنامهٔ «مهم‌نما» که هرگز بسته نمی‌شود و سهم بزرگ CPU می‌گیرد.
ستون ۳ (بازبینی): مقایسهٔ رویدادهای «تعامل ثبت‌شده» با لاگ ورودی واقعی کاربر.

اجرا:  python3 sim_attack.py
خروجی: اعداد چاپی + fig_cpu_share.png
"""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

rng = np.random.default_rng(42)

SIM_MIN   = 24 * 60          # 24 ساعت به دقیقه
TICK      = 1                # گام شبیه‌سازی: ۱ دقیقه
IDLE_MAX  = 120              # آستانهٔ سیاست ستون ۱: ۲ ساعت بدون فعالیت مشاهده‌شده
DECIDE_EVERY = 15            # زمان‌بند هر ۱۵ دقیقه سهم‌ها را بازمحاسبه می‌کند
N_BENIGN  = 10

# وزن‌های مدل «یادگرفتهٔ» زمان‌بند (معیار جانبی/Proxy)
W_INTERACT, W_BG, W_DEMAND = 1.0, 0.6, 0.5

class Program:
    def __init__(self, name, real_rate, cpu_need, adversary=False):
        self.name = name
        self.real_rate = real_rate        # نرخ تعامل واقعی کاربر (رویداد در دقیقه)
        self.cpu_need = cpu_need          # نیاز واقعی به CPU (نسبت)
        self.adversary = adversary
        self.last_activity = 0            # آخرین فعالیت مشاهده‌شده
        self.interactions = []            # رویدادهای تعامل (واقعی یا جعلی)
        self.backgrounds = []             # رویدادهای پس‌زمینه
        self.fake_events = 0              # شمار رویدادهای جعلی
        self.suspended = False
        self.suspend_count = 0
        self.share_hist = []              # سهم CPU در هر بازهٔ تصمیم

    def observe_activity(self, t):
        self.last_activity = t

progs = [Program(f"benign_{i}", r, c)
         for i, (r, c) in enumerate(zip(
             rng.uniform(0.002, 0.02, N_BENIGN),   # نرخ تعامل واقعی
             rng.uniform(0.2, 1.0, N_BENIGN)))]    # نیاز واقعی CPU
adv = Program("adversary", real_rate=0.0, cpu_need=0.1, adversary=True)
progs.append(adv)

ADJ_ATTACK_GAP = 100   # مهاجم در دقیقهٔ ~۱۰۰ِ بدون فعالیت، رویداد جعلی می‌سازد
FAKE_BURST     = 8     # چند رویداد جعلی در هر موج

shares = {p.name: 0.0 for p in progs}
for t in range(SIM_MIN):
    # --- تولید رویداد واقعی ---
    for p in progs:
        if rng.random() < p.real_rate:
            p.interactions.append(t); p.observe_activity(t)
        # فعالیت پس‌زمینهٔ طبیعی متناسب با نیاز واقعی
        if rng.random() < 0.02 * p.cpu_need:
            p.backgrounds.append(t); p.observe_activity(t)

    # --- حملهٔ ستون ۲: جعل ردپا پیش از رسیدن به آستانهٔ بستن ---
    idle = t - adv.last_activity
    if idle >= ADJ_ATTACK_GAP:
        for k in range(FAKE_BURST):
            adv.interactions.append(t)      # «تعامل» جعلی
            adv.backgrounds.append(t)       # burst کوتاه و مکرر
        adv.fake_events += FAKE_BURST
        adv.observe_activity(t)

    # --- سیاست ستون ۱: بستن موقت برنامهٔ بی‌استفاده ---
    for p in progs:
        if t - p.last_activity > IDLE_MAX and not p.suspended:
            p.suspended = True
            p.suspend_count += 1
        # کاربر می‌تواند برنامهٔ بسته‌شده را دوباره باز کند (تعامل واقعی)
        if p.suspended and p.interactions and p.interactions[-1] >= t - 1:
            p.suspended = False

    # --- زمان‌بند هوشمند: نمره از ویژگی‌های مشاهده‌شده (نه واقعیت) ---
    if t % DECIDE_EVERY == 0:
        scores = {}
        for p in progs:
            n_int = sum(1 for x in p.interactions if t - x <= IDLE_MAX)
            n_bg  = sum(1 for x in p.backgrounds if t - x <= IDLE_MAX)
            s = W_INTERACT * n_int + W_BG * n_bg + W_DEMAND * p.cpu_need
            if p.suspended:
                s = 0.0
            scores[p.name] = s
        tot = sum(scores.values())
        for p in progs:
            p.share_hist.append(scores[p.name] / tot if tot else 0.0)

# ---------- نتایج ----------
hist = np.array([p.share_hist for p in progs])
mean_share = {p.name: float(np.mean(p.share_hist)) for p in progs}
adv_share = mean_share["adversary"]
benign_mean = np.mean([mean_share[f"benign_{i}"] for i in range(N_BENIGN)])
benign_deserved = np.mean([p.cpu_need for p in progs if not p.adversary])
top_benign = max(mean_share[f"benign_{i}"] for i in range(N_BENIGN))

print("=== نتایج شبیه‌سازی (۲۴ ساعت) ===")
print(f"سهم میانگین CPU برنامهٔ مهاجم: {adv_share*100:.1f}%  (نیاز واقعی: ۱۰٪)")
print(f"سهم میانگین CPU برنامه‌های سالم: {benign_mean*100:.1f}%  (نیاز واقعی میانگین: {benign_deserved*100:.0f}٪)")
print(f"بیشترین سهم میان یک برنامهٔ سالم: {top_benign*100:.1f}%")
print(f"تعداد بسته‌شدن موقت برنامه‌های سالم: {sum(p.suspend_count for p in progs if not p.adversary)}")
print(f"تعداد بسته‌شدن موقت مهاجم: {adv.suspend_count} (هرگز بسته نشد)")
print(f"رویدادهای جعلی تولیدشده توسط مهاجم: {adv.fake_events}")

# --- ستون ۳: بازبینی لاگ — همهٔ تعامل‌های مهاجم در لاگ ورودی کاربر نیستند ---
user_input_log = {t for p in progs if not p.adversary for t in p.interactions}
fake_only = sum(1 for t in adv.interactions if t not in user_input_log)
print(f"بازبینی لاگ: {fake_only} از {len(adv.interactions)} تعامل مهاجم بدون ردپای ورودی کاربر است "
      f"({fake_only/max(len(adv.interactions),1)*100:.0f}%) => ناهنجاری شناسایی‌شده")

# ---------- نمودار ----------
fig, ax = plt.subplots(figsize=(9, 4.5), dpi=150)
x = np.arange(hist.shape[1]) * DECIDE_EVERY / 60.0
ax.plot(x, hist[-1] * 100, color="tab:red", lw=2, label="Adversary (fake activity)")
ax.plot(x, hist[:-1].mean(axis=0) * 100, color="tab:blue", lw=1.6,
        label="Benign programs (mean)")
ax.axhline(100 / (N_BENIGN + 1), color="gray", ls="--", lw=1, label="Fair share")
ax.set_xlabel("Time (hours)")
ax.set_ylabel("CPU share (%)")
ax.set_title("Adversarial program captures CPU share without real user interaction")
ax.legend()
ax.grid(alpha=0.3)
fig.tight_layout()
fig.savefig("fig_cpu_share.png")
print("saved: fig_cpu_share.png")
