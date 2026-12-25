import math
import unittest
from os.path import join

from _test_paths import (
    NETWORKS_FOR_TESTING_DIR as test_datadir,
)


class TestLeakResults(unittest.TestCase):
    @classmethod
    def setUpClass(self):
        import wntr

        self.wntr = wntr

    @classmethod
    def tearDownClass(self):
        pass

    def test_leak_demand(self):
        inp_file = join(test_datadir, "leaks.inp")
        wn = self.wntr.network.WaterNetworkModel(inp_file)
        wn = self.wntr.morph.split_pipe(wn, "pipe2", "pipe2__B", "leak1")
        leak1 = wn.get_node("leak1")
        leak1.add_leak(wn, area=math.pi / 4.0 * 0.01 ** 2, discharge_coeff=0.75)
        active_control_action = self.wntr.network.ControlAction(
            leak1, "leak_status", True
        )
        inactive_control_action = self.wntr.network.ControlAction(
            leak1, "leak_status", False
        )
        control = self.wntr.network.controls.Control._time_control(
            wn, 4 * 3600, "SIM_TIME", False, active_control_action
        )
        wn.add_control("control1", control)
        control = self.wntr.network.controls.Control._time_control(
            wn, 8 * 3600, "SIM_TIME", False, inactive_control_action
        )
        wn.add_control("control2", control)
        sim = self.wntr.sim.WNTRSimulator(wn)
        results = sim.run_sim()

        for t in results.node["leak_demand"].index:
            if t < 4 * 3600 or t >= 8 * 3600:
                self.assertAlmostEqual(results.node["leak_demand"].at[t, "leak1"], 0.0)
            else:
                self.assertAlmostEqual(
                    results.node["leak_demand"].at[t, "leak1"],
                    0.75
                    * math.pi
                    / 4.0
                    * 0.01 ** 2.0
                    * math.sqrt(2 * 9.81 * results.node["pressure"].loc[t, "leak1"]),
                )

    def test_leak_against_epanet(self):
        inp_file = join(test_datadir, "leaks.inp")
        wn = self.wntr.network.WaterNetworkModel(inp_file)
        wn = self.wntr.morph.split_pipe(wn, "pipe2", "pipe2__B", "leak1")
        leak1 = wn.get_node("leak1")
        leak1.add_leak(
            wn,
            area=math.pi / 4.0 * 0.08 ** 2,
            discharge_coeff=0.75,
            start_time=0,
            end_time=None,
        )
        sim = self.wntr.sim.WNTRSimulator(wn)
        results = sim.run_sim()

        inp_file = join(test_datadir, "epanet_leaks.inp")
        wn = self.wntr.network.WaterNetworkModel(inp_file)
        wn.options.hydraulic.inpfile_units = self.wntr.epanet.util.FlowUnits.CMH
        sim = self.wntr.sim.EpanetSimulator(wn)
        epanet_results = sim.run_sim()

        for link_name, link in wn.links():
            for t in results.link["flowrate"].index:
                self.assertLessEqual(
                    abs(
                        results.link["flowrate"].at[t, link_name]
                        - epanet_results.link["flowrate"].at[t, link_name]
                    ),
                    0.00001,
                )

        for node_name, node in wn.nodes():
            if node_name != "leak1":
                for t in results.node["demand"].index:
                    self.assertLessEqual(
                        abs(
                            results.node["demand"].at[t, node_name]
                            - epanet_results.node["demand"].at[t, node_name]
                        ),
                        0.00001,
                    )
            else:
                for t in results.node["leak_demand"].index:
                    self.assertLessEqual(
                        abs(
                            results.node["leak_demand"].at[t, node_name]
                            - epanet_results.node["demand"].at[t, node_name]
                        ),
                        0.00001,
                    )

        for node_name, node in wn.nodes():
            for t in results.node["head"].index:
                self.assertLessEqual(
                    abs(
                        results.node["head"].at[t, node_name]
                        - epanet_results.node["head"].at[t, node_name]
                    ),
                    0.001,
                )

        for node_name, node in wn.nodes():
            for t in results.node["pressure"].index:
                self.assertLessEqual(
                    abs(
                        results.node["pressure"].at[t, node_name]
                        - epanet_results.node["pressure"].at[t, node_name]
                    ),
                    0.001,
                )

    def test_tank_leak(self):
        # A tank that drains only through a leak, which starts after one
        # hour (issue #439: this used to raise a KeyError)
        wn = self.wntr.network.WaterNetworkModel()
        wn.add_tank("T1", elevation=10, init_level=5, min_level=0, max_level=10, diameter=10)
        wn.add_junction("J1", base_demand=0, elevation=0)
        wn.add_pipe("P1", "T1", "J1", length=100, diameter=0.3, roughness=100)
        wn.options.time.duration = 4 * 3600
        wn.options.time.hydraulic_timestep = 3600
        wn.options.time.report_timestep = 3600

        area = math.pi / 4.0 * 0.05**2
        tank = wn.get_node("T1")
        tank.add_leak(wn, area=area, discharge_coeff=0.75, start_time=3600)

        sim = self.wntr.sim.WNTRSimulator(wn)
        results = sim.run_sim()

        leak = results.node["leak_demand"]["T1"]
        head = results.node["head"]["T1"]
        pressure = results.node["pressure"]["T1"]
        tank_area = math.pi / 4.0 * 10**2
        times = list(leak.index)
        self.assertEqual(times, [0, 3600, 7200, 10800, 14400])

        # No leak before it starts, then the orifice equation on the tank level
        self.assertAlmostEqual(leak[0], 0.0)
        for t in times[1:]:
            self.assertGreater(leak[t], 0.0)
            self.assertAlmostEqual(
                leak[t], 0.75 * area * math.sqrt(2 * 9.81 * pressure[t]), 5
            )

        # The tank loses the leaked volume over each time step
        for t0, t1 in zip(times[:-1], times[1:]):
            self.assertAlmostEqual(
                head[t1] - head[t0], -leak[t0] * (t1 - t0) / tank_area, 5
            )

    # def test_remove_leak_results(self):
    #    inp_file = join(test_datadir. 'net_test_13.inp')
    #    wn = self.wntr.network.WaterNetworkModel(inp_file)
    #    sim = self.wntr.sim.PyomoSimulator(wn)
    #    results1 = sim.run_sim()
    #    j2 = wn.get_node('junction2')
    #    j2.add_leak(math.pi/4.0*0.08**2, 0.75, 4*3600, 12*3600)
    #    j2.remove_leak()
    #    sim = self.wntr.sim.PyomoSimulator(wn)
    #    results2 = sim.run_sim()
    #
    #    self.assertEqual(True, (results1.node == results2.node)['demand'].all().all())
    #    self.assertEqual(True, (results1.node == results2.node)['head'].all().all())
    #    self.assertEqual(True, (results1.node == results2.node)['pressure'].all().all())
    #    self.assertEqual(True, (results1.node == results2.node)['type'].all().all())
    #
    #    self.assertEqual(True, (results1.link == results2.link)['flowrate'].all().all())
    #    self.assertEqual(True, (results1.link == results2.link)['velocity'].all().all())
    #    self.assertEqual(True, (results1.link == results2.link)['type'].all().all())


if __name__ == "__main__":
    unittest.main()

