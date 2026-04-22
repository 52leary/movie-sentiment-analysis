import router from "@/router";

describe("phase 01 router", () => {
  it("contains the required routes", () => {
    const paths = router.getRoutes().map((route) => route.path);
    expect(paths).toEqual(
      expect.arrayContaining(["/login", "/dashboard", "/movies", "/nlp", "/reports", "/user"])
    );
  });
});
