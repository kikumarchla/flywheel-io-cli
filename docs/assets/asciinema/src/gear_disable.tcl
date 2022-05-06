run_command {fw-beta gear --disable file-classifier}
expect "Enter the gear number(s) to disable:"
send_text_to_interactive_process "2-8\r"
expect_prompt
