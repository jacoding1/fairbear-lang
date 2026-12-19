#!/usr/bin/env python3
"""
Fairbear build script - transpiles examples and compiles with cl/gcc/clang
Works cross-platform (Windows/Linux/macOS) with no hardcoded paths
"""
import os
import sys
import subprocess
import platform
from pathlib import Path

def find_compiler():
    """Find available C compiler on the system"""
    compilers = []
    
    # Try different compilers in order of preference
    if platform.system() == "Windows":
        # Try MSVC first, then MinGW/GCC, then Clang
        if subprocess.run(["where", "cl"], capture_output=True).returncode == 0:
            compilers.append(("cl", "msvc"))
        if subprocess.run(["where", "gcc"], capture_output=True).returncode == 0:
            compilers.append(("gcc", "gcc"))
        if subprocess.run(["where", "clang"], capture_output=True).returncode == 0:
            compilers.append(("clang", "clang"))
    else:
        # Unix-like systems
        if subprocess.run(["which", "gcc"], capture_output=True).returncode == 0:
            compilers.append(("gcc", "gcc"))
        if subprocess.run(["which", "clang"], capture_output=True).returncode == 0:
            compilers.append(("clang", "clang"))
        if subprocess.run(["which", "cc"], capture_output=True).returncode == 0:
            compilers.append(("cc", "cc"))
    
    if not compilers:
        raise RuntimeError("No C compiler found. Please install gcc, clang, or MSVC.")
    
    return compilers[0]

def compile_c_file(c_file, runtime_c, output_exe, compiler, compiler_type):
    """Compile C file with runtime to executable"""
    if compiler_type == "msvc":
        # MSVC command line
        cmd = [compiler, "/std:c11", "/O2", c_file, runtime_c, f"/Fe:{output_exe}"]
    else:
        # GCC/Clang command line
        cmd = [compiler, "-std=c11", "-O2", c_file, runtime_c, "-o", output_exe]
    
    print(f"Compiling: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"Compilation failed for {c_file}")
        print("STDOUT:", result.stdout)
        print("STDERR:", result.stderr)
        return False
    
    return True

def transpile_fairbear_file(farrin_file, fairbearc_py, output_c):
    """Transpile fairbear file to C using fairbearc.py"""
    cmd = [sys.executable, str(fairbearc_py), str(farrin_file), str(output_c)]
    print(f"Transpiling: {' '.join(cmd)}")
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"Transpilation failed for {farrin_file}")
        print("STDOUT:", result.stdout)
        print("STDERR:", result.stderr)
        return False
    
    return True

def main():
    # Get project root directory
    script_dir = Path(__file__).parent
    project_root = script_dir.parent
    
    # Key paths
    fairbearc_py = project_root / "fairbearc.py"
    runtime_c = project_root / "runtime.c"
    examples_dir = project_root / "examples"
    
    # Verify required files exist
    if not fairbearc_py.exists():
        print(f"Error: fairbearc.py not found at {fairbearc_py}")
        return 1
    
    if not runtime_c.exists():
        print(f"Error: runtime.c not found at {runtime_c}")
        return 1
    
    if not examples_dir.exists():
        print(f"Error: examples directory not found at {examples_dir}")
        return 1
    
    # Find compiler
    try:
        compiler, compiler_type = find_compiler()
        print(f"Using compiler: {compiler} ({compiler_type})")
    except RuntimeError as e:
        print(f"Error: {e}")
        return 1
    
    # Find all .farrin files in examples
    farrin_files = list(examples_dir.glob("*.farrin"))
    if not farrin_files:
        print("No .farrin files found in examples directory")
        return 0
    
    print(f"Found {len(farrin_files)} fairbear files to build")
    
    success_count = 0
    total_count = len(farrin_files)
    
    for farrin_file in farrin_files:
        print(f"\n--- Building {farrin_file.name} ---")
        
        # Generate output paths
        base_name = farrin_file.stem
        c_file = project_root / f"{base_name}.c"
        
        if platform.system() == "Windows":
            exe_file = project_root / f"{base_name}.exe"
        else:
            exe_file = project_root / base_name
        
        # Transpile Fairbear to C
        if not transpile_fairbear_file(farrin_file, fairbearc_py, c_file):
            print(f"Failed to transpile {farrin_file.name}")
            continue
        
        # Compile C to executable
        if not compile_c_file(str(c_file), str(runtime_c), str(exe_file), compiler, compiler_type):
            print(f"Failed to compile {c_file.name}")
            continue
        
        print(f"Successfully built {exe_file.name}")
        success_count += 1
    
    print(f"\n--- Build Summary ---")
    print(f"Successfully built: {success_count}/{total_count}")
    
    if success_count == total_count:
        print("All builds successful!")
        return 0
    else:
        print("Some builds failed!")
        return 1

if __name__ == "__main__":
    sys.exit(main())
