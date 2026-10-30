"""steps.query: what the rest of the program asks of an action, on the fixture pool's actions (so it holds for an action
in any shape the loaders accept)."""

from __future__ import annotations

from conftest import action, common
from fights.engine.steps import query as Q


def cond(name, turns=None, min_margin=0):
    return Q.Cond(name, turns, min_margin)


class TestRoll:
    def test_a_strike_rolls(self):
        jab = common("jab")
        assert Q.rolls(jab) and not Q.auto(jab)
        assert Q.attack(jab) in ("STR", "AGI", "TEC", "STR|AGI")
        assert Q.defense(jab) and isinstance(Q.to_hit(jab), int)

    def test_help_is_automatic(self):
        help_ = common("help")
        assert Q.auto(help_) and not Q.rolls(help_)
        assert Q.attack(help_) is None and Q.defense(help_) is None and Q.to_hit(help_) == 0

    def test_a_plain_self_action_does_not_roll(self):
        guard = common("guard")
        assert not Q.rolls(guard) and Q.auto(guard)

    def test_scramble_up_rolls_against_clinchers(self):
        scramble = common("scramble_up")
        assert Q.rolls(scramble) and Q.vs_clinchers(scramble)
        assert not Q.vs_clinchers(common("jab"))

    def test_tackle_charges(self):
        assert Q.charge(common("tackle")) and not Q.charge(common("jab"))

    def test_to_hit(self):
        assert Q.to_hit(action(to_hit=-2)) == -2


class TestHarm:
    def test_damage(self):
        a = action(damage="1d8", damage_stat="STR")
        assert Q.damage_dice(a) == "1d8" and Q.damage_stat(a) == "STR" and not Q.held_damage(a)
        assert Q.damage_dice(common("guard")) is None

    def test_held_damage_and_throwing(self):
        swing, throw = common("swing_object"), common("throw_object")
        assert Q.held_damage(swing) and not Q.thrown(swing)
        assert Q.held_damage(throw) and Q.thrown(throw)

    def test_breaking_what_is_held(self):
        assert Q.breaks_held(common("swing_object")) and not Q.breaks_held(common("throw_object"))

    def test_heal_and_breath_and_self_damage(self):
        assert Q.heal(common("help")) == "1d4" and Q.heal(common("jab")) is None
        assert Q.stamina_gain(common("catch_breath")) == 4 and Q.stamina_gain(common("jab")) == 0
        assert Q.self_damage(action(self_damage=2)) == 2 and Q.self_damage(common("jab")) == 0


class TestConditions:
    def test_the_target_ones_in_order_with_their_tiers(self):
        a = action(on_hit=["prone", {"cond": "dazed", "min_margin": 3, "turns": 2}])
        assert Q.conditions(a, "on_hit") == [cond("prone"), cond("dazed", 2, 3)]
        assert Q.conditions(a, "on_crit") == [] and Q.conditions(a, "on_miss") == []

    def test_a_crit_list(self):
        a = action(on_crit=["bleeding"])
        assert Q.conditions(a, "on_crit") == [cond("bleeding")]

    def test_self_ones_on_a_hit_and_on_a_miss(self):
        a = action(on_miss_self=["off_balance"], self_conditions=["guarding"])
        assert Q.conditions(a, "on_miss", "self") == [cond("off_balance")]
        assert Q.conditions(a, "on_hit", "self") == [cond("guarding")]
        assert Q.conditions(a, "on_crit", "self") == []

    def test_applying_skips_tiers_the_margin_misses(self):
        entries = Q.conditions(action(on_hit=["prone", {"cond": "dazed", "min_margin": 3}]), "on_hit")
        assert Q.applying(entries) == [("prone", None), ("dazed", None)]
        assert Q.applying(entries, 2) == [("prone", None)]
        assert Q.applying(entries, 3) == [("prone", None), ("dazed", None)]

    def test_removals(self):
        a = action(remove_self_conditions=["prone"], remove_target_conditions=["dazed"])
        assert Q.removes(a, "self") == ["prone"] and Q.removes(a) == ["dazed"]
        assert Q.removes_own(a, "prone") and not Q.removes_own(a, "dazed")


class TestPlaces:
    def test_set_range_move_push_drag_flee(self):
        assert Q.set_range(common("throw")) == "striking"
        assert Q.move(common("close_in")) == "dash" and Q.move(common("back_off")) == "disengage"
        assert Q.move(common("jab")) is None
        assert Q.push(common("shove")) == 1 and Q.push(common("jab")) is None
        assert Q.drag(common("drag")) and Q.drag(common("jab")) is None
        assert Q.flee(common("flee")) and not Q.flee(common("jab"))

    def test_closing_is_a_step_in_from_apart(self):
        assert Q.closing(common("tackle")) and not Q.closing(common("jab"))
        assert not Q.closing(action(range=["apart", "striking"], move="dash"))

    def test_slipping_gets_out_of_reach(self):
        assert Q.slipping(action(range=["clinch"], set_range="apart"))
        assert not Q.slipping(action(range=["clinch"], set_range="apart", push=1))

    def test_a_throw_lands_the_defender_prone_at_striking(self):
        throw = common("throw")
        assert Q.landing(throw) and not Q.landing(common("shove"))
        assert not Q.landing(action(range=["clinch"], set_range="striking"))

    def test_splits(self):
        assert Q.splits(common("jab"))
        assert not Q.splits(common("tackle")) and not Q.splits(common("drag"))
        assert not Q.splits(action(range=["clinch"], set_range="apart"))


class TestObjectsHoldsMinds:
    def test_picking_up_and_disarming(self):
        assert Q.picks_up(common("pick_up")) and not Q.picks_up(common("jab"))
        assert Q.disarm(action(disarm=True)) and not Q.disarm(common("jab"))

    def test_the_choke_is_a_submission_with_defaults(self):
        spec = Q.submission(common("choke"))
        assert spec["lock_at"] == 2 and spec["pass_out"]
        assert Q.submission(common("jab")) is None
        assert Q.submission(action(range=["clinch"], submission=True)) == {"lock_at": 2}

    def test_a_compulsion_with_defaults(self):
        spec = Q.compel(common("compel_duel"))
        assert spec["target"] == "actor" and spec["turns"] == 1 and spec["resist"]["dc"] == 8
        assert spec["category"] == [] and spec["actions"] == ["close_in"]
        assert Q.compel(common("jab")) is None

    def test_an_interrupt(self):
        a = action(interrupt={"min_margin": 2})
        assert Q.interrupt(a) == {"range": "striking", "min_margin": 2}
        assert Q.interrupt(common("jab")) is None

    def test_what_is_more_than_words(self):
        assert Q.affects_target(common("jab")) and Q.affects_target(common("shove"))
        assert not Q.affects_target(action(on_hit=["rattled"]))
        assert not Q.affects_target(common("compel_duel"))
