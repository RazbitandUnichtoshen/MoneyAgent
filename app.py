from __future__ import annotations

import os
import subprocess
import sys
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox

FROZEN = bool(getattr(sys, "frozen", False))
ROOT = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent
LOGS = ROOT / "logs"
RUN_LOG = LOGS / "moneyagent.log"


def command(*args):
    return [sys.executable, "--cli", *args] if FROZEN else [sys.executable, str(ROOT / "main.py"), *args]


def cli_mode():
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        sys.argv = [sys.argv[0], *sys.argv[2:]]
        import main
        main.main()
        raise SystemExit(0)


class Desktop:
    def __init__(self, root):
        self.root, self.process = root, None
        self.process_log_handle = None
        root.title("MoneyAgent")
        root.geometry("760x540")
        root.minsize(620, 440)
        root.configure(bg="#17191f")
        tk.Label(root, text="MoneyAgent", bg="#17191f", fg="#f0f2f6",
                 font=("Segoe UI", 23, "bold")).pack(anchor="w", padx=22, pady=(18, 0))
        tk.Label(root, text="Локальный агент поиска заработка", bg="#17191f",
                 fg="#aab1bf", font=("Segoe UI", 10)).pack(anchor="w", padx=23)
        self.status = tk.StringVar(value="Готов. Сначала проверь систему.")
        tk.Label(root, textvariable=self.status, bg="#242832", fg="#e7eaf0",
                 anchor="w", padx=14, pady=10).pack(fill="x", padx=22, pady=14)

        row = tk.Frame(root, bg="#17191f")
        row.pack(fill="x", padx=22)
        self.button(row, "Запустить сейчас", self.start, True).pack(side="left", padx=(0, 8))
        self.button(row, "Остановить", self.stop).pack(side="left", padx=(0, 8))
        self.button(row, "Проверить систему", self.doctor).pack(side="left")
        self.button(row, "Установить Ollama + модель", self.install_ollama).pack(side="left", padx=(8, 0))

        row = tk.Frame(root, bg="#17191f")
        row.pack(fill="x", padx=22, pady=10)
        self.button(row, "Почасовой запуск", self.hourly).pack(side="left", padx=(0, 8))
        self.button(row, "Отчёты", lambda: self.open(ROOT / "reports")).pack(side="left", padx=(0, 8))
        self.button(row, "Папка приложения", lambda: self.open(ROOT)).pack(side="left", padx=(0, 8))
        self.button(row, "Журнал", lambda: self.open(RUN_LOG)).pack(side="left")

        tk.Label(root, text="Вывод и результаты", bg="#17191f", fg="#aab1bf",
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=22, pady=(8, 5))
        self.output = tk.Text(root, bg="#0f1116", fg="#d6dbe5", insertbackground="white",
                              relief="flat", font=("Consolas", 9), wrap="word")
        self.output.pack(fill="both", expand=True, padx=22, pady=(0, 10))
        self.show("Готов к работе. Нажми «Установить Ollama + модель», затем «Проверить систему».")
        tk.Label(root, text="Настройки, база, отчёты и журналы хранятся рядом с приложением.",
                 bg="#17191f", fg="#818999", font=("Segoe UI", 8)).pack(anchor="w", padx=22, pady=(0, 12))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.poll()

    def button(self, parent, text, action, primary=False):
        return tk.Button(parent, text=text, command=action,
            bg="#536dfe" if primary else "#2b303b", fg="white",
            activebackground="#7185ff" if primary else "#3a414e",
            activeforeground="white", relief="flat", borderwidth=0,
            padx=13, pady=9, cursor="hand2", font=("Segoe UI", 9, "bold"))

    def show(self, text):
        self.output.delete("1.0", "end")
        self.output.insert("end", text[-16000:])
        self.output.see("end")

    def append(self, text):
        self.output.insert("end", text)
        self.output.see("end")
        if int(self.output.index("end-1c").split(".")[0]) > 500:
            self.output.delete("1.0", "200.0")

    def log(self, text):
        LOGS.mkdir(exist_ok=True)
        with (LOGS / "desktop.log").open("a", encoding="utf-8") as f:
            f.write(f"[{datetime.now().astimezone().isoformat()}] {text}\n")

    def start(self):
        if self.process and self.process.poll() is None:
            return
        LOGS.mkdir(exist_ok=True)
        f = RUN_LOG.open("a", encoding="utf-8")
        self.process_log_handle = f
        f.write(f"\n===== GUI START {datetime.now().astimezone().isoformat()} =====\n")
        f.flush()
        try:
            self.process = subprocess.Popen(command("run"), cwd=ROOT, stdin=subprocess.DEVNULL,
                stdout=f, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.status.set(f"Агент работает (PID {self.process.pid}).")
            self.log(f"Запущен процесс PID {self.process.pid}")
            self.show("Цикл запущен. Подробный вывод записывается в logs\\moneyagent.log.")
        except Exception as exc:
            f.close()
            self.process_log_handle = None
            messagebox.showerror("Ошибка запуска", str(exc))

    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            self.status.set("Отправлена команда остановки…")
            self.log("Пользователь остановил процесс агента.")
        else:
            self.status.set("Агент сейчас не запущен.")

    def background(self, args, label, timeout=240):
        self.status.set(label + "…")
        def work():
            try:
                result = subprocess.run(command(*args), cwd=ROOT, capture_output=True,
                    text=True, encoding="utf-8", errors="replace", timeout=timeout,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                output = (result.stdout or "") + (result.stderr or "")
                if result.returncode:
                    output += f"\nКоманда завершилась с кодом {result.returncode}."
                self.root.after(0, lambda value=output, ok=(result.returncode == 0): self.done(label, value, ok))
            except Exception as exc:
                message = str(exc)
                self.root.after(0, lambda value=message: self.done(label, "Ошибка: " + value, False))
        threading.Thread(target=work, daemon=True).start()

    def done(self, label, output, success=True):
        self.status.set(label + (" — готово" if success else " — ошибка"))
        self.show(output or "Готово.")

    def install_ollama(self):
        script = ROOT / "scripts" / "install_ollama_and_model.ps1"
        if not script.exists():
            messagebox.showerror("Нет файла", f"Не найден установщик: {script}")
            return
        if not messagebox.askyesno("Установка Ollama",
            "Скачать официальный установщик Ollama и модель qwen2.5:7b? "
            "Потребуется интернет и несколько гигабайт свободного места."):
            return
        self.status.set("Устанавливаю Ollama и загружаю модель…")
        def work():
            try:
                LOGS.mkdir(exist_ok=True)
                output_parts = []
                with (LOGS / "ollama-install.log").open("a", encoding="utf-8") as log:
                    log.write(f"\\n===== INSTALL START {datetime.now().astimezone().isoformat()} =====\\n")
                    process = subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy",
                        "Bypass", "-File", str(script)], cwd=ROOT, stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                        bufsize=1, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    def stop_if_timed_out():
                        if process.poll() is None:
                            process.kill()
                    timer = threading.Timer(3600, stop_if_timed_out)
                    timer.daemon = True
                    timer.start()
                    for line in process.stdout:
                        output_parts.append(line)
                        log.write(line)
                        log.flush()
                        self.root.after(0, lambda value=line: self.append(value))
                    code = process.wait()
                    timer.cancel()
                    if code:
                        output_parts.append(f"\\nУстановка завершилась с кодом {code}.\\n")
                    output = "".join(output_parts)
                    self.root.after(0, lambda value=output, ok=(code == 0): self.done("Установка Ollama", value, ok))
            except Exception as exc:
                message = str(exc)
                self.root.after(0, lambda value=message: self.done("Установка Ollama", "Ошибка: " + value, False))
        threading.Thread(target=work, daemon=True).start()

    def doctor(self):
        self.background(("doctor",), "Проверка Python, Ollama, модели и базы")

    def hourly(self):
        script = ROOT / "scripts" / "install_hourly_task.ps1"
        if not script.exists():
            messagebox.showerror("Нет файла", f"Не найден установщик: {script}")
            return
        if not messagebox.askyesno("Почасовой запуск",
            "Создать задачу Windows, которая запускает MoneyAgent каждый час?"):
            return
        self.status.set("Настраиваю почасовой запуск…")
        def work():
            try:
                result = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy",
                    "Bypass", "-File", str(script)], cwd=ROOT, capture_output=True,
                    text=True, encoding="utf-8", errors="replace", timeout=90,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                output = (result.stdout or "") + (result.stderr or "")
                if result.returncode:
                    output += f"\nОшибка установки, код {result.returncode}."
                self.root.after(0, lambda value=output, ok=(result.returncode == 0): self.done("Почасовой запуск", value, ok))
            except Exception as exc:
                message = str(exc)
                self.root.after(0, lambda value=message: self.done("Почасовой запуск", "Ошибка: " + value, False))
        threading.Thread(target=work, daemon=True).start()

    def open(self, path):
        if path.suffix:
            path.parent.mkdir(parents=True, exist_ok=True)
        else:
            path.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            messagebox.showinfo("Пока пусто", f"Ещё не создано: {path}")
            return
        try:
            os.startfile(str(path))
        except OSError as exc:
            messagebox.showerror("Не удалось открыть", str(exc))

    def poll(self):
        if self.process:
            code = self.process.poll()
            if code is None:
                self.status.set(f"Агент работает (PID {self.process.pid}).")
            else:
                self.status.set(f"Цикл завершён, код {code}.")
                self.process = None
                if self.process_log_handle:
                    self.process_log_handle.close()
                    self.process_log_handle = None
                try:
                    self.show(RUN_LOG.read_text(encoding="utf-8", errors="replace")[-12000:])
                except OSError:
                    pass
        self.root.after(1000, self.poll)

    def close(self):
        if self.process and self.process.poll() is None:
            if not messagebox.askyesno("MoneyAgent работает", "Остановить текущий цикл и закрыть?"):
                return
            self.stop()
        self.root.destroy()


def main():
    if os.name != "nt":
        raise SystemExit("MoneyAgent Desktop предназначен для Windows.")
    cli_mode()
    root = tk.Tk()
    Desktop(root)
    root.mainloop()


if __name__ == "__main__":
    main()
