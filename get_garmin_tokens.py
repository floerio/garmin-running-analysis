#!/usr/bin/env python3
"""
Get Garmin Connect OAuth tokens and save them for Docker container use.

This script authenticates with Garmin Connect and saves the OAuth tokens
to a directory that can be volume-mounted into your Docker container.

Usage:
    # Method 1: Use environment variables
    GARMIN_EMAIL=your@email.com GARMIN_PASSWORD=yourpassword python get_garmin_tokens.py
    
    # Method 2: Use .env file
    python get_garmin_tokens.py
    
    # Method 3: Pass as arguments
    python get_garmin_tokens.py --email your@email.com --password yourpassword
    
    # Method 4: Auto-copy to VPS after getting tokens
    python get_garmin_tokens.py --copy-to-vps ht2

The tokens will be saved to ./data/garmin_tokens/ and optionally copied to your VPS.
"""

import os
import sys
import argparse
import subprocess
from pathlib import Path
from garminconnect import Garmin, GarminConnectAuthenticationError, GarminConnectTooManyRequestsError


def get_credentials():
    """Get credentials from environment variables or .env file."""
    email = os.getenv("GARMIN_EMAIL")
    password = os.getenv("GARMIN_PASSWORD")
    
    # Try to load from .env file if not in environment
    if not email or not password:
        env_path = Path(".env")
        if env_path.exists():
            with open(env_path) as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        key, value = line.split("=", 1)
                        key = key.strip()
                        value = value.strip()
                        if key == "GARMIN_EMAIL":
                            email = value
                        elif key == "GARMIN_PASSWORD":
                            password = value
    
    return email, password


def copy_to_vps(vps_host: str, local_dir: Path):
    """Copy tokens to VPS and restart container."""
    print(f"\n📤 Copying tokens to VPS: {vps_host}...")
    
    # Remote directory that maps to /root/.garminconnect in container
    remote_dir = "~/apps/garmin-running-analysis/data/garmin_tokens"
    
    # Copy the entire directory to the remote location
    # The volume mount is: ./data/garmin_tokens:/root/.garminconnect
    try:
        subprocess.run(
            ["scp", "-r", str(local_dir), f"{vps_host}:{remote_dir}"],
            check=True,
            capture_output=True
        )
        print(f"✅ Tokens copied to {vps_host}:{remote_dir}")
    except subprocess.CalledProcessError as e:
        print(f"❌ Failed to copy tokens: {e}")
        print(f"   Error: {e.stderr.decode() if e.stderr else 'Unknown error'}")
        return
    
    # Restart container
    print(f"\n🔄 Restarting container on {vps_host}...")
    try:
        subprocess.run(
            ["ssh", vps_host, f"cd ~/apps/garmin-running-analysis && docker compose restart"],
            check=True,
            capture_output=True
        )
        print("✅ Container restarted!")
    except subprocess.CalledProcessError as e:
        print(f"❌ Failed to restart container: {e}")
        print(f"   Error: {e.stderr.decode() if e.stderr else 'Unknown error'}")
        return
    
    print(f"\n🎉 All done! Your Garmin sync should now work on {vps_host}")
    print(f"   Check logs with: ssh {vps_host} 'docker logs garmin-running-analysis'")


def main():
    parser = argparse.ArgumentParser(
        description="Get Garmin Connect OAuth tokens for Docker container use"
    )
    parser.add_argument("--email", help="Garmin Connect email address")
    parser.add_argument("--password", help="Garmin Connect password")
    parser.add_argument(
        "--output-dir", 
        default="./data/garmin_tokens",
        help="Directory to save tokens (default: ./data/garmin_tokens)"
    )
    parser.add_argument(
        "--copy-to-vps", 
        type=str,
        default=None,
        help="SSH host to copy tokens to (e.g., 'ht2'). Tokens will be copied to ~/apps/garmin-running-analysis/ and container will be restarted."
    )
    args = parser.parse_args()
    
    # Get credentials
    email = args.email or os.getenv("GARMIN_EMAIL")
    password = args.password or os.getenv("GARMIN_PASSWORD")
    
    if not email or not password:
        email, password = get_credentials()
    
    if not email or not password:
        print("Error: GARMIN_EMAIL and GARMIN_PASSWORD must be set")
        print("  Option 1: Set environment variables")
        print("  Option 2: Create a .env file with GARMIN_EMAIL and GARMIN_PASSWORD")
        print("  Option 3: Use --email and --password arguments")
        sys.exit(1)
    
    print(f"Authenticating with Garmin Connect as {email}...")
    
    try:
        # Initialize Garmin client
        garmin = Garmin(email=email, password=password)
        
        # Login - this will get OAuth1 and OAuth2 tokens
        garmin.login()
        
        print("✅ Authentication successful!")
        
        # Create output directory
        output_dir = Path(args.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Save tokens using the client's dump method
        print(f"Saving tokens to {output_dir.absolute()}/...")
        garmin.client.dump(str(output_dir))
        
        # Also save as base64 for alternative storage
        token_base64 = garmin.client.dumps()
        with open(output_dir / "garmin_tokens.json", "w") as f:
            f.write(token_base64)
        
        print("✅ Tokens saved successfully!")
        print(f"\nTokens directory: {output_dir.absolute()}")
        
        # Copy to VPS if requested
        if args.copy_to_vps:
            copy_to_vps(args.copy_to_vps, output_dir)
        else:
            print("\nTo use with Docker:")
            print(f"  scp -r {output_dir} ht2:~/apps/garmin-running-analysis/")
            print("  ssh ht2 'cd ~/apps/garmin-running-analysis && docker compose restart'")
        
    except GarminConnectTooManyRequestsError as e:
        print(f"❌ Rate limited by Garmin: {e}")
        print("\nThis is likely due to Cloudflare blocking the SSO endpoints.")
        print("Try again later, or use browser-based authentication.")
        print("\nWorkaround: Use the 'react' branch of python-garminconnect with Playwright")
        sys.exit(1)
    except GarminConnectAuthenticationError as e:
        print(f"❌ Authentication failed: {e}")
        print("Check your email and password.")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
