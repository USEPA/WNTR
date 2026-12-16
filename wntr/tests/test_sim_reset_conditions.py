import unittest
import warnings
from os.path import join

import matplotlib.pylab as plt
import wntr

from _test_paths import (
    EXAMPLES_NETWORKS_DIR as ex_datadir,
)

### These tests need to be updated to be real tests, not graphics and use additional networks


class Test_Reset_Conditions(unittest.TestCase):
    @classmethod
    def setUpClass(self):

        self.inp_file = join(ex_datadir, "Net3.inp")
        wn = wntr.network.WaterNetworkModel(self.inp_file)

        wn.options.time.duration = 100 * 3600
        sim = wntr.sim.EpanetSimulator(wn)
        self.benchmarck_results = sim.run_sim()

        plt.figure()
        ax = plt.gca()
        self.benchmarck_results.node["pressure"].plot(ax=ax, title="Benchmark")

    @classmethod
    def tearDownClass(self):
        pass

    def test_epanetsim_continue(self):

        plt.figure()
        ax = plt.gca()

        wn = wntr.network.WaterNetworkModel(self.inp_file)

        sim = wntr.sim.EpanetSimulator(wn)

        wn.options.time.duration = 12 * 3600
        results1 = sim.run_sim()
        results1.node["pressure"].plot(ax=ax)

        wn.options.time.duration = 56 * 3600
        results2 = sim.run_sim()
        results2.node["pressure"].plot(ax=ax)

        wn.options.time.duration = 100 * 3600
        results3 = sim.run_sim()
        results3.node["pressure"].plot(ax=ax, title="EPANETsim_continue")

    def test_wntrsim_continue(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")

            plt.figure()
            ax = plt.gca()

            wn = wntr.network.WaterNetworkModel(self.inp_file)

            sim = wntr.sim.WNTRSimulator(wn)

            wn.options.time.duration = 12 * 3600
            results1 = sim.run_sim()
            results1.node["pressure"].plot(ax=ax)

            wn.options.time.duration = 56 * 3600
            results2 = sim.run_sim()
            results2.node["pressure"].plot(ax=ax)

            wn.options.time.duration = 100 * 3600
            wntr.network.write_inpfile(wn, "temp_Net3_epanet.inp")

            results3 = sim.run_sim()
            results3.node["pressure"].plot(ax=ax, title="WNTRSim_continue")

    def test_epanetsim_reset(self):
        plt.figure()
        ax = plt.gca()

        wn = wntr.network.WaterNetworkModel(self.inp_file)

        sim = wntr.sim.EpanetSimulator(wn)

        wn.options.time.duration = 100 * 3600
        results1 = sim.run_sim()
        results1.node["pressure"].plot(ax=ax, title="EPANETsim_reset1")

        plt.figure()
        ax = plt.gca()

        wn.options.time.duration = 100 * 3600
        results2 = sim.run_sim()
        results2.node["pressure"].plot(ax=ax, title="EPANETsim_reset2")

    def test_wntrsim_reset(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")

            plt.figure()
            ax = plt.gca()

            wn = wntr.network.WaterNetworkModel(self.inp_file)

            sim = wntr.sim.WNTRSimulator(wn)

            wn.options.time.duration = 100 * 3600
            results1 = sim.run_sim()
            results1.node["pressure"].plot(ax=ax, title="WNTRsim_reset1")

            plt.figure()
            ax = plt.gca()

            wn.options.time.duration = 100 * 3600
            results2 = sim.run_sim()
            results2.node["pressure"].plot(ax=ax, title="WNTRsim_reset2")

    # def test_both_continue(self):

    #     plt.figure()
    #     ax = plt.gca()

    #     wn = wntr.network.WaterNetworkModel(self.inp_file)

    #     sim = wntr.sim.WNTRSimulator(wn)
    #     wn.options.time.duration = 12*3600
    #     results1 = sim.run_sim()
    #     results1.node['pressure'].plot(ax=ax)

    #     sim = wntr.sim.EpanetSimulator(wn)
    #     wn.options.time.duration = 56*3600
    #     results2 = sim.run_sim()
    #     results2.node['pressure'].plot(ax=ax)

    #     sim = wntr.sim.WNTRSimulator(wn)
    #     wn.options.time.duration = 100*3600
    #     results3 = sim.run_sim()
    #     results3.node['pressure'].plot(ax=ax, title='Switch_combo')


class TestSimulatorFixes(unittest.TestCase):
    def test_restart_with_time_rule_continues_clock(self):
        from wntr.network.controls import ControlAction, Rule, SimTimeCondition
        from wntr.network import LinkStatus

        def model(duration):
            wn = wntr.network.WaterNetworkModel(join(ex_datadir, "Net1.inp"))
            pipe = wn.get_link("110")
            wn.add_control("r", Rule(SimTimeCondition(wn, "<", 3600), [ControlAction(pipe, "status", LinkStatus.Closed)],
                                     [ControlAction(pipe, "status", LinkStatus.Open)], name="r"))
            wn.options.time.duration = duration
            return wn

        full = wntr.sim.WNTRSimulator(model(24 * 3600)).run_sim()
        wn = model(12 * 3600)
        wntr.sim.WNTRSimulator(wn).run_sim()
        wn.options.time.duration = 24 * 3600
        second = wntr.sim.WNTRSimulator(wn).run_sim()
        self.assertGreater(second.node["head"].index[0], 12 * 3600)
        diff = (second.node["head"] - full.node["head"].loc[second.node["head"].index]).abs().max().max()
        self.assertLess(diff, 1e-6)

    def test_repeated_runs_do_not_pile_up_observers(self):
        wn = wntr.network.WaterNetworkModel(join(ex_datadir, "Net1.inp"))
        wn.options.time.duration = 3600
        counts = []
        for _ in range(3):
            wn.reset_initial_values()
            wntr.sim.WNTRSimulator(wn).run_sim()
            _, control = next(iter(wn.controls()))
            counts.append(len(control.actions()[0]._observers))
        self.assertEqual(counts[0], counts[2])

    def test_scipy_solver(self):
        import scipy.optimize
        wn = wntr.network.WaterNetworkModel(join(ex_datadir, "Net1.inp"))
        wn.options.time.duration = 2 * 3600
        newton = wntr.sim.WNTRSimulator(wn).run_sim()
        wn.reset_initial_values()
        fsolve = wntr.sim.WNTRSimulator(wn).run_sim(solver=scipy.optimize.fsolve)
        self.assertLess((newton.node["head"] - fsolve.node["head"]).abs().max().max(), 1e-3)

    def test_reservoir_head_uses_pattern_start(self):
        wn = wntr.network.WaterNetworkModel()
        wn.add_pattern("p", [1, 2])
        wn.add_reservoir("R", base_head=10, head_pattern="p")
        wn.add_junction("J", base_demand=0.0)
        wn.add_pipe("P", "R", "J")
        wn.options.time.pattern_start = 3600
        results = wntr.sim.WNTRSimulator(wn).run_sim()
        self.assertAlmostEqual(results.node["head"].loc[0, "R"], 20)

    def test_epanet_default_files_are_private(self):
        import os
        wn = wntr.network.WaterNetworkModel(join(ex_datadir, "Net1.inp"))
        before = set(os.listdir("."))
        wntr.sim.EpanetSimulator(wn).run_sim()
        self.assertEqual(set(os.listdir(".")), before)
        wntr.sim.EpanetSimulator(wn).run_sim(file_prefix="kept")
        self.assertTrue(os.path.exists("kept.inp"))


if __name__ == "__main__":
    unittest.main()
