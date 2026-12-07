import tkinter as tk


class AtmCabinet(tk.Canvas):
    """Perspective drawing with a native control panel mounted in its screen."""

    def __init__(self, parent, *, card_inserted=False, cash_dispensed=False):
        super().__init__(parent, width=720, height=484, bg="#e6eceb", highlightthickness=0)
        self.create_rectangle(0, 391, 720, 484, fill="#cbd6d4", outline="")
        self.create_oval(94, 424, 640, 470, fill="#a8b9b7", outline="")
        self.create_polygon(552, 37, 617, 62, 617, 411, 552, 455, fill="#33464b", outline="#23383d", width=2)
        self.create_polygon(113, 37, 552, 37, 617, 62, 175, 63, fill="#b7cacd", outline="#52686d", width=2)
        self.create_rectangle(113, 37, 552, 455, fill="#dce4e4", outline="#52686d", width=2)
        self.create_rectangle(116, 40, 549, 87, fill="#184947", outline="")
        self.create_text(138, 63, text="BUHNROP BANK  /  ATM", anchor="w", fill="#efffff", font=("Segoe UI", 15, "bold"))
        self.create_oval(517, 56, 530, 69, fill="#a8f5bd", outline="")
        self.create_rectangle(137, 101, 528, 312, fill="#2e4147", outline="#1c292d", width=2)
        self.create_rectangle(148, 106, 517, 307, fill="#102b29", outline="")
        self.panel = tk.Frame(self, bg="#102b29", padx=12, pady=8)
        self.create_window(148, 106, anchor="nw", window=self.panel, width=369, height=201)
        self.create_polygon(136, 321, 526, 321, 510, 373, 152, 373, fill="#a4b5b7", outline="#657a7c")
        self.create_text(173, 337, text="CASH", anchor="w", fill="#283c3e", font=("Segoe UI", 9, "bold"))
        self.create_rectangle(173, 349, 342, 361, fill="#1c2c30", outline="#52686d")
        self.create_text(391, 337, text="CARD", anchor="w", fill="#283c3e", font=("Segoe UI", 9, "bold"))
        self.create_rectangle(391, 349, 490, 361, fill="#1c2c30", outline="#52686d")
        if card_inserted:
            self.create_polygon(407, 353, 474, 353, 483, 382, 407, 382, fill="#2a766a", outline="#133b39")
            self.create_line(408, 368, 479, 368, fill="#a8f5bd", width=3)
        if cash_dispensed:
            for offset in (0, 5, 10):
                self.create_polygon(187, 356 + offset, 322, 356 + offset, 317, 377 + offset, 179, 377 + offset,
                                    fill="#a8dcac", outline="#396652")
        self.create_line(114, 391, 551, 391, fill="#9aafaf", width=2)
        self.create_rectangle(116, 437, 549, 453, fill="#8ba2a5", outline="")
