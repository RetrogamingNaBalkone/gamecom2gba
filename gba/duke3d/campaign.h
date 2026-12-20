#pragma once

// The same route covers all episode boundaries, including the final wrap.
static unsigned campaign_next(unsigned level, unsigned extended) {
    if (extended) {
        if (level==2) return 4; // Toxic Dump -> Launching Facility
        if (level==4) return 3;
        if (level==3) return 5;
    } else if (level==3 || level==8 || level==13) {
        return level==13 ? 0 : level+2;
    }
    return level==14 ? 0 : level+1;
}
