"""Flattened tahwil chains are re-split into routes (pipeline/routes.py)."""

from routes import split_routes


def no_attestation(_t, _s):
    return False


def test_linear_chain_is_left_alone():
    seq = ["umar", "alqama", "muhammad", "yahya", "sufyan", "humaydi"]
    gens = [1, 2, 5, 6, 8, 10]
    trunk, segments = split_routes(seq, gens, no_attestation, marker=False)
    assert trunk == seq and segments == []


def test_tahwil_splits_into_routes_from_the_pivot():
    # Sunan al-Nasa'i 75: three routes, all from Yahya ibn Sa'id
    seq = ["umar", "alqama", "muhammad", "yahya", "ibn_mubarak", "sulayman",
           "malik", "ibn_qasim", "harith", "hammad", "yahya_habib"]
    gens = [1, 2, 5, 6, 8, 10, 7, 9, 11, 8, 10]
    trunk, segments = split_routes(seq, gens, no_attestation, marker=True)
    assert trunk == ["umar", "alqama", "muhammad", "yahya"]
    assert [s for _, s in segments] == [["ibn_mubarak", "sulayman"], ["malik", "ibn_qasim", "harith"],
                                        ["hammad", "yahya_habib"]]
    assert all(at == 3 for at, _ in segments)


def test_attested_teacher_and_route_length_choose_the_pivot():
    # Sunan Ibn Majah 4227: Layth -> Ibn Rumh and Yazid -> Ibn Abi Shayba,
    # both from Yahya. Yazid also heard from al-Layth, so attestation alone
    # is ambiguous; equal route lengths settle it on Yahya.
    seq = ["umar", "alqama", "muhammad", "yahya", "layth", "ibn_rumh", "yazid", "ibn_abi_shayba"]
    gens = [1, 2, 5, 6, 7, 10, 9, 10]
    attested = {("yahya", "yazid"), ("layth", "yazid")}
    trunk, segments = split_routes(seq, gens, lambda t, s: (t, s) in attested, marker=True)
    assert trunk[-1] == "yahya"
    assert [s for _, s in segments] == [["layth", "ibn_rumh"], ["yazid", "ibn_abi_shayba"]]


def test_one_generation_step_back_without_marker_is_not_split():
    seq = ["a", "b", "c", "d"]
    gens = [1, 3, 2, 4]
    trunk, segments = split_routes(seq, gens, no_attestation, marker=False)
    assert segments == []


def test_repeated_narrator_is_the_convergence_point():
    # Sahih Muslim 7292: "Qutayba from al-Layth; ha; Ibn Rumh from al-Layth,
    # from Nafi', from Ibn Umar". Al-Layth is named twice; both routes run
    # through him and nobody heard directly from Ibn Umar without Nafi'.
    seq = ["ibn_umar", "nafi", "layth", "ibn_rumh", "layth", "qutayba"]
    gens = [1, 3, 7, 10, 7, 10]
    attested = {("ibn_umar", "layth"), ("nafi", "layth")}
    trunk, segments = split_routes(seq, gens, lambda t, s: (t, s) in attested, marker=True)
    assert trunk == ["ibn_umar", "nafi", "layth"]
    assert segments == [(2, ["ibn_rumh"]), (2, ["qutayba"])]
