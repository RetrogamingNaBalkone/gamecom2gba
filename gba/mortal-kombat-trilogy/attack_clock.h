// First damage tick after Down+A at a 20-pixel gap, in cartridge ID order.
// Motaro and Shao Khan have no crouching uppercut. Keep the action
// deadline independent of startup so faster contact does not speed recovery.
static const uint8_t uppercut_startup[13]={4,7,3,9,1,2,9,10,9,0,0,8,8};

// Refresh ceilings in cartridge ID order. The shortest complete reference
// action bounds recovery. A faster pre-clock action keeps its existing limit.
// Ground columns: 2,3,12,14,15,18,19,20,22,23,24,28,29.
// The final three columns bound the entire backward, vertical and forward
// flight when a strike replaces the jump art. Plain jumps are unaffected.
static const uint8_t attack_limits[13][16]={
    {56, 53, 28, 32, 23, 30, 54, 38, 48, 15, 15, 85, 87, 61, 41, 61},
    {53, 72, 44, 23, 23, 33, 51, 36, 48, 42, 42, 72, 58, 59, 41, 60},
    {45, 59, 34, 31, 23, 30, 51, 36, 31, 43, 42, 80, 97, 62, 42, 63},
    {55, 73, 42, 21, 21, 35, 53, 38, 47, 41, 41, 140, 88, 58, 39, 58},
    {54, 53, 30, 32, 23, 28, 52, 38, 67, 16, 16, 54, 50, 64, 42, 64},
    {55, 53, 27, 30, 21, 29, 53, 37, 65, 14, 14, 40, 51, 61, 40, 61},
    {28, 28, 15, 21, 21, 34, 66, 44, 80, 13, 13, 69, 84, 58, 38, 58},
    {27, 53, 35, 23, 23, 42, 66, 38, 88, 16, 16, 49, 85, 58, 40, 59},
    {45, 45, 35, 23, 23, 57, 66, 36, 55, 43, 43, 84, 85, 60, 40, 59},
    {0, 0, 29, 32, 32, 0, 0, 0, 37, 36, 36, 66, 53, 0, 0, 0},
    {0, 0, 25, 25, 25, 0, 0, 0, 33, 33, 34, 58, 62, 0, 0, 0},
    {54, 72, 44, 23, 24, 34, 52, 37, 49, 43, 43, 54, 73, 60, 42, 60},
    {55, 73, 42, 21, 21, 35, 53, 38, 47, 41, 41, 74, 108, 58, 39, 57},
};
static int attack_duration(int fighter,int move)
{
    static const int8_t index[]={
        -1,-1,0,1,-1,-1,-1,-1,-1,15,-1,-1,2,-1,3,4,-1,-1,5,6,7,-1,8,9,10,-1,-1,-1,11,12
    };
    if((unsigned)move>=sizeof(index) || index[move]<0) return 0;
    // The selection tick also advances the countdown before presentation.
    return attack_limits[fighter][index[move]]+1;
}
static int attack_pose_time(struct Fighter *f)
{
    // Round absolute boundaries, never the individual pose intervals.
    // Remaining poses must each get a visible tick, even after keypad windup.
    int units=f->sequence[-1];
    f->pose_units+=f->frame[0];
    int end=(f->pose_units*f->attack_span+units/2)/units;
    int remaining=f->sequence[0]-1-f->step;
    int duration=end-(f->attack_span-f->attack_left);
    if(f->step==1 && f->windup) duration=f->windup;
    return clamp(duration,1,f->attack_left-remaining);
}
