import os

def generate_startup_command():
    print("\n--- ASA Startup Command Generator (3azmeo Edition V25) ---")
    print("This tool safely injects sync scripts into your existing Pelican Startup Command.\n")

    # 1. Get Full Command
    print("Please paste your FULL Pelican Startup Command (Copy everything from the panel):")
    original_cmd = input("> ").strip()

    if not original_cmd:
        print("Error: Command cannot be empty.")
        return
    
    # Verify the command structure
    split_keyword = "proton run"
    if split_keyword not in original_cmd:
        print(f"Error: Could not find '{split_keyword}' in the command. Make sure you pasted the full command.")
        return

    # 2. Menu
    print("\nSelect Injection Type:")
    print("1) ASA API + Global INI Sync (Full Package)")
    print("2) Global INI Sync Only")
    print("3) ASA API Only")

    choice = input("Enter number (1-3): ").strip()

    # --- Injection Blocks ---

    # INI Sync Logic
    ini_block = (
        "echo \"--- [3azmeo Script] Syncing Central INI Files ---\"; "
        "cp -f /home/container/asa-ini-config/Game.ini ./ShooterGame/Saved/Config/WindowsServer/Game.ini; "
        "cp -f /home/container/asa-ini-config/GameUserSettings.ini ./ShooterGame/Saved/Config/WindowsServer/GameUserSettings.ini; "
        "echo \"--- [3azmeo Script] Sync Complete ---\"; "
    )

    # ASA API Logic (Sync Part)
    api_sync_block = (
        "echo \"--- [3azmeo Script] Checking AsaApi ---\"; "
        "if [ -d \"/home/container/asa-api\" ] && [ \"$(ls -A /home/container/asa-api)\" ]; then "
        "echo \"--- [3azmeo Script] AsaApi Injected...\"; "
        "rm -f ./ShooterGame/Binaries/Win64/version.dll; "
        "cp -rf /home/container/asa-api/* ./ShooterGame/Binaries/Win64/; "
        "else echo \"AsaApi Mount empty or missing. Skipping.\"; fi; "
    )

    # ASA API Logic (Override Part - Must be inline with proton)
    api_override_env = "WINEDLLOVERRIDES=\"version=n,b\" "

    # --- Reconstruction Logic ---
    # We split the command at 'proton run' to inject items before and inline.
    # part[0] contains trap, rmv, etc.
    # part[1] contains the rest of the arguments and tail.
    
    parts = original_cmd.split(split_keyword, 1)
    pre_proton = parts[0]
    post_proton = parts[1]

    injected_cmd = ""

    if choice == '1': # Full Package
        injected_cmd = f"{pre_proton}{ini_block}{api_sync_block}{api_override_env}{split_keyword}{post_proton}"

    elif choice == '2': # INI Only
        injected_cmd = f"{pre_proton}{ini_block}{split_keyword}{post_proton}"

    elif choice == '3': # API Only
        injected_cmd = f"{pre_proton}{api_sync_block}{api_override_env}{split_keyword}{post_proton}"

    else:
        print("Invalid choice.")
        return

    print("\n" + "="*50)
    print("GENERATED STARTUP COMMAND (Copy & Paste to Pelican):")
    print("="*50)
    print(injected_cmd)
    print("="*50 + "\n")

if __name__ == "__main__":
    generate_startup_command()
