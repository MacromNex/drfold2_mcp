#!/usr/bin/env python3
"""Regressions for refinement input validation and OpenMM preparation."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
TMP_ROOT = Path("/data1024/macromnex/tmp/drfold2_mcp/tests")
FIXTURE = ROOT / "examples" / "data" / "test_sequence.fasta"
sys.path.insert(0, str(SCRIPTS))

from basic_prediction import run_basic_prediction
from structure_refinement import (
    prepare_pdb_for_openmm,
    run_structure_refinement,
)


class RefinementContractTest(unittest.TestCase):
    def setUp(self):
        TMP_ROOT.mkdir(parents=True, exist_ok=True)
        self.temp_dir = Path(
            tempfile.mkdtemp(prefix="refinement-contract-", dir=str(TMP_ROOT))
        )
        self.mock_pdb = self.temp_dir / "mock.pdb"
        result = run_basic_prediction(
            input_file=FIXTURE,
            output_file=self.mock_pdb,
            config={"use_mock": True},
        )
        self.assertTrue(result["success"], result)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_rejects_non_positive_steps(self):
        output = self.temp_dir / "negative.pdb"
        with self.assertRaises(ValueError):
            run_structure_refinement(
                input_file=self.mock_pdb,
                output_file=output,
                config={"steps": -1, "use_mock": True},
            )
        self.assertFalse(output.exists())

    def test_rejects_fasta_as_pdb(self):
        output = self.temp_dir / "fasta.pdb"
        with self.assertRaises(ValueError):
            run_structure_refinement(
                input_file=FIXTURE,
                output_file=output,
                config={"steps": 10, "use_mock": True},
            )
        self.assertFalse(output.exists())

    def test_real_refinement_rejects_incomplete_rna_residues(self):
        output = self.temp_dir / "incomplete.pdb"
        with self.assertRaisesRegex(ValueError, "incomplete RNA residues"):
            run_structure_refinement(
                input_file=self.mock_pdb,
                output_file=output,
                config={"steps": 10, "use_mock": False},
            )
        self.assertFalse(output.exists())

    def test_prepare_pdb_uses_terminal_suffixes_and_keeps_rna_atoms(self):
        prepared = self.temp_dir / "prepared.pdb"
        self.assertTrue(prepare_pdb_for_openmm(self.mock_pdb, prepared))

        original_atoms = [
            line
            for line in self.mock_pdb.read_text().splitlines()
            if line.startswith("ATOM")
        ]
        prepared_atoms = [
            line for line in prepared.read_text().splitlines() if line.startswith("ATOM")
        ]
        self.assertEqual(len(prepared_atoms), len(original_atoms) - 1)
        self.assertEqual(prepared_atoms[0][17:20], " U5")
        self.assertEqual(prepared_atoms[-1][17:20], " G3")
        self.assertFalse(
            any(
                line[12:16].strip() == "P" and int(line[22:26]) == 1
                for line in prepared_atoms
            )
        )
        self.assertTrue(
            any(line[12:16].strip() == "P" for line in prepared_atoms[1:])
        )

    def test_prepare_pdb_removes_complete_5_prime_phosphate(self):
        phosphorylated = self.temp_dir / "phosphorylated.pdb"
        lines = self.mock_pdb.read_text().splitlines(keepends=True)
        first_residue = int(
            next(line for line in lines if line.startswith("ATOM"))[22:26]
        )
        first_atom = next(
            line
            for line in lines
            if line.startswith("ATOM") and int(line[22:26]) == first_residue
        )
        phosphate_oxygen_lines = [
            f"{first_atom[:6]}{serial:5d}{first_atom[11:12]}"
            f"{atom_name:>4}{first_atom[16:]}"
            for serial, atom_name in ((121, "OP1"), (122, "OP2"), (123, "OP3"))
        ]
        phosphorylated.write_text("".join(phosphate_oxygen_lines + lines))

        prepared = self.temp_dir / "prepared-phosphorylated.pdb"
        self.assertTrue(prepare_pdb_for_openmm(phosphorylated, prepared))

        first_residue_atoms = {
            line[12:16].strip()
            for line in prepared.read_text().splitlines()
            if line.startswith("ATOM") and int(line[22:26]) == first_residue
        }
        self.assertTrue(first_residue_atoms)
        self.assertFalse(
            first_residue_atoms.intersection({"P", "OP1", "OP2", "OP3"})
        )
        self.assertIn("O5'", first_residue_atoms)

    def test_prepare_pdb_skips_incomplete_leading_residue(self):
        with_leading_fragment = self.temp_dir / "leading-fragment.pdb"
        lines = self.mock_pdb.read_text().splitlines(keepends=True)
        first_atom = next(line for line in lines if line.startswith("ATOM"))
        fragment_atom_name = "O3'"
        fragment_line = (
            f"{first_atom[:6]}{124:5d}{first_atom[11:12]}"
            f"{fragment_atom_name:>4}{first_atom[16:22]}{0:4d}{first_atom[26:]}"
        )
        with_leading_fragment.write_text(fragment_line + "".join(lines))

        prepared = self.temp_dir / "prepared-leading-fragment.pdb"
        self.assertTrue(
            prepare_pdb_for_openmm(with_leading_fragment, prepared)
        )

        prepared_atoms = [
            line for line in prepared.read_text().splitlines() if line.startswith("ATOM")
        ]
        residue_numbers = [int(line[22:26]) for line in prepared_atoms]
        self.assertNotIn(0, residue_numbers)
        first_residue_atoms = {
            line[12:16].strip()
            for line in prepared_atoms
            if int(line[22:26]) == residue_numbers[0]
        }
        self.assertIn("O5'", first_residue_atoms)
        self.assertFalse(
            first_residue_atoms.intersection({"P", "OP1", "OP2", "OP3"})
        )

    @staticmethod
    def _atom_line(serial: int, residue: int, chain: str) -> str:
        return (
            f"ATOM  {serial:5d}  O5'   A {chain}{residue:4d}    "
            f"{0.0:8.3f}{0.0:8.3f}{0.0:8.3f}  1.00  0.00           O\n"
        )

    def test_prepare_pdb_tracks_terminal_residues_per_chain(self):
        source = self.temp_dir / "two-chains.pdb"
        lines = [
            self._atom_line(1, 1, "A"),
            self._atom_line(2, 2, "A"),
        ]
        lines.extend(
            self._atom_line(index + 3, residue, "B")
            for index, residue in enumerate(range(1, 11))
        )
        source.write_text("".join(lines) + "END\n", encoding="utf-8")
        prepared = self.temp_dir / "two-chains-prepared.pdb"

        self.assertTrue(prepare_pdb_for_openmm(source, prepared))

        names = {
            (line[21], int(line[22:26])): line[17:20]
            for line in prepared.read_text().splitlines()
            if line.startswith("ATOM")
        }
        self.assertEqual(names[("A", 1)], " A5")
        self.assertEqual(names[("A", 2)], " A3")
        self.assertEqual(names[("B", 1)], " A5")
        self.assertEqual(names[("B", 10)], " A3")
        self.assertEqual(names[("B", 5)], "  A")


if __name__ == "__main__":
    unittest.main()
