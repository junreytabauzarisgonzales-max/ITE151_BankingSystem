import json
import os
import sys
import webbrowser
from datetime import datetime
from decimal import Decimal, InvalidOperation
from importlib.util import find_spec
from pathlib import Path


# The project's Windows Python install can use the extracted Tcl/Tk runtime.
if os.name == "nt" and find_spec("tkinter") is None:
    tk_runtime = Path(__file__).with_name(".venv") / "tk-runtime"
    tk_dlls = tk_runtime / "DLLs"
    if (tk_dlls / "_tkinter.pyd").is_file():
        _tk_dll_directory = os.add_dll_directory(str(tk_dlls))
        sys.path.extend((str(tk_runtime / "Lib"), str(tk_dlls)))
        os.environ.setdefault("TCL_LIBRARY", (tk_runtime / "tcl" / "tcl8.6").as_posix())
        os.environ.setdefault("TK_LIBRARY", (tk_runtime / "tcl" / "tk8.6").as_posix())

import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4

from atm_cabinet import AtmCabinet

API = f"http://127.0.0.1:{os.getenv('BANK_PORT', '8000')}"
BANK_NAME = "BuhnRop Bank"


def pesos(centavos):
    return f"PHP {Decimal(centavos) / 100:,.2f}"


class BankWindow(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(BANK_NAME)
        self.geometry("860x650")
        self.minsize(780, 610)
        self.token = None
        self.atm_token = None
        self.atm_guest = False
        self.presented_card = None
        self.local_testing = False
        source_logo = tk.PhotoImage(file=str(Path(__file__).with_name("bank-logo.png")))
        self.logo = source_logo.subsample(9)
        self.iconphoto(True, self.logo)
        self.body = ttk.Frame(self, padding=24)
        self.body.pack(fill="both", expand=True)
        self.show_login()

    def request(self, path, data=None):
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if self.atm_token and path.startswith("/atm/"):
            headers["X-ATM-Token"] = self.atm_token
        payload = None if data is None else json.dumps(data).encode()
        try:
            with urlopen(Request(API + path, data=payload, headers=headers), timeout=15) as response:
                return json.load(response)
        except HTTPError as error:
            try:
                detail = json.load(error).get("detail")
            except ValueError:
                detail = None
            if isinstance(detail, list):
                detail = "Check the fields and try again."
            messagebox.showerror(BANK_NAME, detail or f"Request failed ({error.code}).", parent=self)
        except (URLError, TimeoutError):
            messagebox.showerror(BANK_NAME, "Could not reach the local FastAPI server.", parent=self)
        return None

    def clear(self):
        for child in self.body.winfo_children():
            child.destroy()

    def brand(self, parent):
        ttk.Label(
            parent, text=f"  {BANK_NAME}", image=self.logo, compound="left",
            padding=(0, 0, 8, 0), font=("Segoe UI", 21, "bold"),
        ).pack(side="left")

    def show_login(self):
        self.token = None
        self.atm_token = None
        self.clear()
        header = ttk.Frame(self.body)
        header.pack(fill="x")
        self.brand(header)
        ttk.Button(header, text="ATM portal", command=self.open_guest_atm).pack(side="right")
        ttk.Label(self.body, text="Use a fictional username and a password of at least 8 characters.").pack(anchor="w", pady=(6, 18))
        ttk.Label(self.body, text="Username").pack(anchor="w")
        username = ttk.Entry(self.body, width=34)
        username.pack(anchor="w", pady=(0, 10))
        ttk.Label(self.body, text="Password").pack(anchor="w")
        password = ttk.Entry(self.body, width=34, show="•")
        password.pack(anchor="w", pady=(0, 16))

        def authenticate(path):
            result = self.request(path, {"username": username.get().strip(), "password": password.get()})
            if result is not None:
                self.token = result["token"]
                self.show_account()

        buttons = ttk.Frame(self.body)
        buttons.pack(anchor="w")
        ttk.Button(buttons, text="Sign in", command=lambda: authenticate("/login")).pack(side="left")
        ttk.Button(buttons, text="Open an account", command=lambda: authenticate("/signup")).pack(side="left", padx=8)
        password.bind("<Return>", lambda event: authenticate("/login"))
        username.focus_set()

    def show_account(self):
        account = self.request("/account")
        if account is None:
            return
        self.clear()
        header = ttk.Frame(self.body)
        header.pack(fill="x")
        self.brand(header)
        ttk.Button(header, text="Sign out", command=self.show_login).pack(side="right")
        ttk.Label(header, text=account["username"]).pack(side="right", padx=12)
        if not account["verified"]:
            ttk.Label(self.body, text="Account opening is pending identity verification.").pack(anchor="w", pady=12)
            config = self.request("/settings") or {}
            self.local_testing = config.get("local_testing", False)
            if self.local_testing:
                ttk.Button(self.body, text="Simulate Didit approval",
                           command=lambda: self.perform("/demo/verify", {})).pack(anchor="w")
            else:
                ttk.Button(self.body, text="Open Didit verification", command=self.start_identity).pack(anchor="w")
                ttk.Button(self.body, text="Check verification status", command=self.check_identity).pack(anchor="w", pady=8)
            return
        config = self.request("/settings") or {}
        self.local_testing = config.get("local_testing", False)
        ttk.Label(self.body, text=f'Demo balance   {pesos(account["balance"])}', font=("Segoe UI", 16)).pack(anchor="w", pady=(12, 4))
        number = account["account_number"]
        row = ttk.Frame(self.body)
        row.pack(fill="x")
        ttk.Label(row, text=f"Account number   {number}").pack(side="left")
        ttk.Button(row, text="Copy", command=lambda: self.copy_number(number)).pack(side="left", padx=8)
        actions = ttk.Frame(self.body)
        actions.pack(fill="x", pady=12)
        ttk.Button(actions, text="Deposit", command=self.deposit).pack(side="left")
        if not self.local_testing:
            ttk.Button(actions, text="Pending deposits", command=lambda: self.check_deposit("/deposits")).pack(side="left", padx=8)
        ttk.Button(actions, text="Transfer", command=self.transfer).pack(side="left", padx=8)
        ttk.Button(actions, text="ATM", command=self.open_atm).pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="Refresh", command=self.show_account).pack(side="left")

        columns = ("date", "transaction", "account", "amount")
        history = ttk.Treeview(self.body, columns=columns, show="headings")
        for column, title, width in zip(columns, ("Date and time", "Transaction", "Other account", "Amount"), (165, 160, 140, 135)):
            history.heading(column, text=title)
            history.column(column, width=width, minwidth=80, anchor="e" if column == "amount" else "w")
        history.pack(fill="both", expand=True)
        transactions = self.request("/transactions")
        for item in transactions or []:
            outgoing = item["direction"] == "out"
            kind = {
                "deposit": "Deposit",
                "withdrawal": "ATM withdrawal",
                "transfer": "Transfer sent" if outgoing else "Transfer received",
            }[item["kind"]]
            other = item["recipient"] if outgoing else item["sender"]
            local_time = datetime.fromisoformat(item["created_at"]).astimezone().strftime("%Y-%m-%d %H:%M")
            amount = ("−" if outgoing else "+") + pesos(item["amount"])
            history.insert("", "end", values=(local_time, kind, other or "—", amount))

    def copy_number(self, number):
        self.clipboard_clear()
        self.clipboard_append(number)

    def perform(self, path, data):
        if self.request(path, data) is not None:
            self.show_account()

    def ask_amount(self, title):
        raw = simpledialog.askstring(title, "Amount in PHP (up to 100,000.00)", parent=self)
        if raw is None:
            return None
        try:
            amount = Decimal(raw.strip())
            if not amount.is_finite() or not 0 < amount <= 100_000:
                raise InvalidOperation
            centavos = amount * 100
            if centavos != centavos.to_integral_value():
                raise InvalidOperation
            return int(centavos)
        except InvalidOperation:
            messagebox.showerror(title, "Enter a positive amount with up to two decimal places.", parent=self)
            return None

    def deposit(self):
        self.begin_deposit("/demo/deposits" if self.local_testing else "/deposits")

    def start_identity(self):
        if not messagebox.askokcancel(
            "Didit sandbox verification",
            "Didit will open in your browser. Use the sandbox sample documents and test data. "
            "Didit processes what you submit to return a verification result. Continue?",
            parent=self,
        ):
            return
        result = self.request("/identity/start", {})
        if result is not None:
            fragment = urlencode({"session": result["url"]})
            webbrowser.open(f"{API}/identity/browser#{fragment}")

    def check_identity(self):
        result = self.request("/identity/check", {})
        if result is not None:
            messagebox.showinfo("Didit verification", f"Status: {result['status']}", parent=self)
            self.show_account()

    def begin_deposit(self, path, on_local=None):
        amount = self.ask_amount("Deposit virtual funds")
        if amount is not None:
            result = self.request(path, {"amount": amount, "request_id": uuid4().hex})
            if result is not None:
                if "url" in result:
                    webbrowser.open(result["url"])
                    if messagebox.askyesno("PayMongo test checkout", "Finished in PayMongo? Check payment status now?", parent=self):
                        self.refresh_deposit(path, result["id"], on_local)
                elif on_local is None:
                    self.show_account()
                else:
                    on_local()

    def check_deposit(self, path, on_paid=None):
        items = self.request(path)
        if items is None:
            return
        if not items:
            messagebox.showinfo("Pending deposits", "No pending deposits.", parent=self)
            return
        window = tk.Toplevel(self)
        window.title("Pending deposits")
        window.transient(self)
        panel = ttk.Frame(window, padding=12)
        panel.pack(fill="both", expand=True)
        for row, item in enumerate(items):
            ttk.Label(panel, text=f'{pesos(item["amount"])}  ·  {item["id"][-8:]}').grid(row=row, column=0, padx=6, pady=4)
            ttk.Button(panel, text="Open checkout", command=lambda entry=item: webbrowser.open(entry["url"])).grid(row=row, column=1, padx=4)
            ttk.Button(
                panel, text="Check status",
                command=lambda entry=item: (window.destroy(), self.refresh_deposit(path, entry["id"], on_paid)),
            ).grid(row=row, column=2, padx=4)

    def refresh_deposit(self, path, checkout_id, on_paid=None):
        result = self.request(f"{path}/{checkout_id}/check", {})
        if result is None:
            return
        if result["credited"]:
            messagebox.showinfo("Deposit", "Virtual funds credited.", parent=self)
            (on_paid or self.show_account)()
        else:
            messagebox.showinfo("Deposit", "Payment has not been confirmed. Check again after checkout.", parent=self)

    def transfer(self, path="/transfers", on_paid=None):
        recipient = simpledialog.askstring("Transfer", "Recipient account number", parent=self)
        if not recipient:
            return
        recipient = recipient.strip().lower()
        if len(recipient) != 12 or any(character not in "0123456789abcdef" for character in recipient):
            messagebox.showerror("Transfer", "Enter the recipient's 12-character account number.", parent=self)
            return
        amount = self.ask_amount("Transfer")
        if amount is not None and messagebox.askyesno("Confirm transfer", f"Send {pesos(amount)} to {recipient}?", parent=self):
            result = self.request(path, {"recipient": recipient, "amount": amount, "request_id": uuid4().hex})
            if result is not None:
                (on_paid or self.show_account)()

    def open_atm(self):
        self.atm_guest = False
        card = self.request("/card")
        if card is not None:
            self.show_atm(card["last_four"])

    def open_guest_atm(self):
        self.atm_guest = True
        self.presented_card = None
        self.show_atm(None)

    def present_card(self):
        number = simpledialog.askstring("Insert virtual card", "Enter the 12-character account number shown on your virtual card.", parent=self)
        if not number:
            return
        number = number.strip().lower()
        if len(number) != 12 or any(digit not in "0123456789abcdef" for digit in number):
            messagebox.showerror("ATM", "Enter a valid 12-character virtual card number.", parent=self)
            return
        self.presented_card = number
        self.show_atm(None, "pin")

    def show_atm(self, last_four, stage="ready", balance=None, cash=None):
        self.clear()
        header = ttk.Frame(self.body)
        header.pack(fill="x")
        self.brand(header)
        if stage == "ready":
            ttk.Button(header, text="Back to sign-in" if self.atm_guest else "Back to account",
                       command=self.show_login if self.atm_guest else self.show_account).pack(side="right")
        else:
            ttk.Button(header, text="Eject card", command=lambda: self.eject_card(last_four)).pack(side="right")
            if stage == "amount":
                ttk.Button(header, text="ATM menu", command=lambda: self.show_atm(last_four, "unlocked")).pack(side="right", padx=8)

        cabinet = AtmCabinet(self.body, card_inserted=stage != "ready", cash_dispensed=cash is not None)
        cabinet.pack(pady=(8, 0))
        screen = cabinet.panel

        if stage == "ready" and self.atm_guest:
            self.atm_display(screen, "Insert your virtual card")
            ttk.Button(screen, text="Insert virtual card", command=self.present_card).pack(anchor="w", pady=8)
        elif stage == "ready" and last_four is None:
            self.atm_display(screen, "Create a virtual card to use the ATM.")
            ttk.Button(screen, text="Create virtual card", command=self.create_card).pack(anchor="w", pady=8)
        elif stage == "ready":
            self.atm_display(screen, "Insert your virtual card")
            account = self.request("/account")
            if account is not None:
                self.atm_display(screen, f'Virtual card number   {account["account_number"]}')
                ttk.Button(screen, text="Copy card number", command=lambda: self.copy_number(account["account_number"])).pack(anchor="w", pady=4)
            ttk.Button(
                screen, text=f"Insert virtual card  •••• {last_four}",
                command=lambda: self.show_atm(last_four, "pin"),
            ).pack(anchor="w")
        elif stage == "pin":
            self.atm_display(screen, "Card inserted  ·  Enter your PIN")
            self.atm_keypad(screen, "Unlock", lambda pin: self.unlock_atm(last_four, pin), 4, masked=True)
        elif stage == "amount":
            self.atm_display(screen, "Withdraw cash  ·  PHP 100 increments")
            self.atm_keypad(screen, "Review withdrawal", lambda amount: self.confirm_withdrawal(last_four, amount), 5)
        elif stage == "statement":
            self.atm_display(screen, "Recent transactions")
            for item in balance:
                sign = "−" if item["direction"] == "out" else "+"
                self.atm_display(screen, f'{item["kind"].title()}    {sign}{pesos(item["amount"])}')
            if not balance:
                self.atm_display(screen, "No transactions yet.")
            ttk.Button(screen, text="ATM menu", command=lambda: self.show_atm(last_four, "unlocked")).pack(anchor="w")
        else:
            if cash is not None:
                self.atm_display(screen, f"Cash dispensed   {pesos(cash)}")
            self.atm_display(screen, f"Available balance   {pesos(balance)}" if balance is not None else "Select a transaction")
            menu = tk.Frame(screen, bg="#102b29")
            menu.pack(anchor="w", pady=4)
            refresh = lambda: self.atm_balance(last_four)
            actions = (
                ("Balance inquiry", refresh),
                ("Deposit", lambda: self.begin_deposit("/atm/deposits", refresh)),
                ("Transfer", lambda: self.transfer("/atm/transfer", refresh)),
                ("Withdraw cash", lambda: self.show_atm(last_four, "amount")),
                ("Mini statement", lambda: self.atm_statement(last_four)),
                ("Pending deposits", lambda: self.check_deposit("/atm/deposits", refresh)),
            )
            for index, (label, action) in enumerate(actions):
                ttk.Button(menu, text=label, command=action, width=19).grid(row=index // 2, column=index % 2, padx=(0, 5), pady=2)

    @staticmethod
    def atm_display(parent, text):
        tk.Label(parent, text=text, foreground="#d8fff1", background="#102b29",
                 font=("Segoe UI", 11)).pack(anchor="w")

    def atm_keypad(self, parent, action, submit, limit, *, masked=False):
        digits = tk.StringVar()

        def validate(value):
            return len(value) <= limit and all(digit in "0123456789" for digit in value)

        row = ttk.Frame(parent)
        row.pack(anchor="w", pady=(0, 3))
        entry = ttk.Entry(
            row, textvariable=digits, validate="key", validatecommand=(self.register(validate), "%P"),
            show="•" if masked else "", width=12,
        )
        entry.pack(side="left")
        ttk.Button(row, text=action, command=lambda: submit(digits.get())).pack(side="left", padx=8)
        entry.bind("<Return>", lambda event: submit(digits.get()))
        entry.focus_set()
        keypad = ttk.Frame(parent)
        keypad.pack(anchor="w")

        for index, key in enumerate(("1", "2", "3", "4", "5", "6", "7", "8", "9", "Clear", "0", "⌫")):
            def press(value=key):
                if value == "Clear":
                    digits.set("")
                elif value == "⌫":
                    digits.set(digits.get()[:-1])
                elif len(digits.get()) < limit:
                    digits.set(digits.get() + value)

            ttk.Button(keypad, text=key, width=6, command=press).grid(row=index // 3, column=index % 3, padx=2, pady=1)

    def create_card(self):
        pin = simpledialog.askstring("Virtual card", "Choose a four-digit demo PIN.", show="•", parent=self)
        if pin is None:
            return
        if len(pin) != 4 or any(digit not in "0123456789" for digit in pin):
            messagebox.showerror("Virtual card", "Enter exactly four digits.", parent=self)
            return
        confirmation = simpledialog.askstring("Virtual card", "Confirm your demo PIN.", show="•", parent=self)
        if confirmation is None:
            return
        if confirmation != pin:
            messagebox.showerror("Virtual card", "The PIN entries must match.", parent=self)
            return
        result = self.request("/card", {"pin": pin})
        if result is not None:
            self.show_atm(result["last_four"])

    def unlock_atm(self, last_four, pin):
        if len(pin) != 4:
            messagebox.showerror("ATM", "Enter all four PIN digits.", parent=self)
            return
        path = "/atm/insert" if self.atm_guest else "/atm/unlock"
        data = {"pin": pin, "card_number": self.presented_card} if self.atm_guest else {"pin": pin}
        result = self.request(path, data)
        if result is not None:
            self.atm_token = result["atm_token"]
            self.show_atm(result["last_four"], "unlocked")

    def atm_balance(self, last_four):
        result = self.request("/atm/balance")
        if result is not None:
            self.show_atm(last_four, "unlocked", result["balance"])

    def atm_statement(self, last_four):
        result = self.request("/atm/history")
        if result is not None:
            self.show_atm(last_four, "statement", result)

    def confirm_withdrawal(self, last_four, amount):
        pesos_requested = int(amount or "0")
        if not 100 <= pesos_requested <= 20_000 or pesos_requested % 100:
            messagebox.showerror("ATM", "Enter PHP 100 to 20,000 in multiples of 100.", parent=self)
            return
        centavos = pesos_requested * 100
        if messagebox.askyesno("ATM", f"Withdraw {pesos(centavos)}?", parent=self):
            result = self.request("/atm/withdraw", {
                "amount": centavos, "atm_token": self.atm_token, "request_id": uuid4().hex,
            })
            if result is not None:
                self.show_atm(last_four, "unlocked", result["balance"], cash=centavos)

    def eject_card(self, last_four):
        if self.atm_token:
            self.request("/atm/eject", {"atm_token": self.atm_token})
            self.atm_token = None
        self.presented_card = None
        self.show_atm(None if self.atm_guest else last_four)


if __name__ == "__main__":
    BankWindow().mainloop()
