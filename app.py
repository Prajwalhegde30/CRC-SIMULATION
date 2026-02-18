from flask import Flask, render_template, request
from markupsafe import Markup

app = Flask(__name__)


def xor(a, b):
    return ''.join('0' if x == y else '1' for x, y in zip(a, b)).lstrip("0") or "0"


def crc_division(data, generator):
    append = len(generator) - 1
    data_appended = data + "0" * append

    steps = []
    temp = data_appended
    pos = 0

    while len(temp) >= len(generator):
        part = temp[:len(generator)]
        if part[0] == "1":
            result = xor(part, generator)
            op = f"{part} XOR {generator} = {result}"
        else:
            zeros = "0" * len(generator)
            result = xor(part, zeros)
            op = f"{part} XOR {zeros} = {result}"

        temp = result + temp[len(generator):]
        steps.append({
            "step_no": pos + 1,
            "before": part,
            "after": result,
            "operation": op,
            "remaining": temp
        })

        pos += 1
        temp = temp.lstrip("0") or "0"

    return temp, steps, data_appended


def highlight_differences(original, received):
    changes = []
    out1, out2 = [], []

    for i, (a, b) in enumerate(zip(original, received)):
        if a != b:
            changes.append(i)
            out1.append(f"<span class='bit-diff'>{a}</span>")
            out2.append(f"<span class='bit-diff'>{b}</span>")
        else:
            out1.append(a)
            out2.append(b)

    if not changes:
        return Markup(original), Markup(received), "No error", 0, []

    if len(changes) == 1:
        typee = "Single-bit error"
    else:
        burst = all(changes[i + 1] == changes[i] + 1 for i in range(len(changes) - 1))
        typee = f"Burst error of length {len(changes)}" if burst else f"Multi-bit error ({len(changes)} bits)"

    return Markup("".join(out1)), Markup("".join(out2)), typee, len(changes), changes


# ---------- TEXT → BINARY / HEX HELPERS ----------
def text_to_binary(s: str) -> str:
    # 8-bit ASCII per character
    return ''.join(f'{ord(c):08b}' for c in s)


def binary_to_hex(bits: str) -> str:
    if not bits:
        return ""
    pad = (4 - len(bits) % 4) % 4
    bits_padded = '0' * pad + bits
    return hex(int(bits_padded, 2))[2:].upper()


@app.route("/", methods=["GET", "POST"])
def index():

    ctx = {
        "data_bits": "",
        "generator": "",
        "check_bits": "",
        "steps": [],
        "data_appended": "",
        "remainder": "",
        "final_frame": "",
        "check_result": "",
        "highlight_sent": "",
        "highlight_recv": "",
        "error_type": "",
        "error_positions": [],
        "sim_status": "",
        "log_events": [],
        "text_message": "",
        "text_binary": "",
        "text_hex": "",
    }

    if request.method == "POST":
        data = request.form.get("data_bits", "").strip()
        generator = request.form.get("generator", "").strip()
        recv = request.form.get("check_bits", "").strip()
        text_msg = request.form.get("text_message", "").strip()

        ctx["data_bits"] = data
        ctx["generator"] = generator
        ctx["check_bits"] = recv
        ctx["text_message"] = text_msg

        log = []

        # ---- Text → Binary / Hex conversion ----
        text_binary = text_to_binary(text_msg) if text_msg else ""
        text_hex = binary_to_hex(text_binary) if text_binary else ""
        ctx["text_binary"] = text_binary
        ctx["text_hex"] = text_hex

        # If user gave text but no manual data bits → use text's binary as data bits
        if text_msg and not data:
            data = text_binary
            ctx["data_bits"] = data
            log.append(f"Converted text '{text_msg}' to binary and used it as data bits.")

        if not data or not generator:
            ctx["check_result"] = "Please enter either Data bits or Text, and a Generator."
            ctx["log_events"] = log
            return render_template("index.html", **ctx)

        # ---------- Sender side CRC ----------
        rem, steps, appended = crc_division(data, generator)
        final_frame = data + rem

        ctx["remainder"] = rem
        ctx["steps"] = steps
        ctx["data_appended"] = appended
        ctx["final_frame"] = final_frame

        log.append(f"Sender computed CRC remainder = {rem}.")
        log.append(f"Final frame to send = {final_frame}.")

        # If no received bits -> assume ideal (no error) for sim
        if recv == "":
            ctx["sim_status"] = "no_error"
            log.append("No received bits given – simulation assumes no error on the link.")
            ctx["log_events"] = log
            return render_template("index.html", **ctx)

        if len(recv) != len(final_frame):
            ctx["check_result"] = "Received bits length doesn't match sent frame length."
            ctx["sim_status"] = "error"
            ctx["log_events"] = log
            return render_template("index.html", **ctx)

        # ---------- Receiver side CRC ----------
        recv_rem, _, _ = crc_division(recv, generator)

        sent_h, recv_h, etype, weight, positions = highlight_differences(final_frame, recv)
        ctx["highlight_sent"] = sent_h
        ctx["highlight_recv"] = recv_h
        ctx["error_type"] = etype
        ctx["error_positions"] = positions

        if set(recv_rem) == {"0"}:
            ctx["check_result"] = "No error detected at receiver (remainder = 0)."
            ctx["sim_status"] = "no_error"
            log.append("Receiver: CRC OK.")
        else:
            ctx["check_result"] = f"CRC ERROR detected (remainder = {recv_rem})."
            ctx["sim_status"] = "error"
            log.append("Receiver: CRC mismatch → frame dropped.")

        if positions:
            log.append(f"Bit flips detected at positions: {positions}. ({etype})")

        ctx["log_events"] = log
        return render_template("index.html", **ctx)

    return render_template("index.html", **ctx)


if __name__ == "__main__":
    app.run(debug=True)
